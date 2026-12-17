use tauri::Manager;

mod oauth;
mod live;
mod session;
mod upload;

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .setup(|app| {
            use tauri::tray::{TrayIconBuilder, TrayIconEvent, MouseButton, MouseButtonState};

            // App state: at most one active capture session
            app.manage(std::sync::Mutex::new(Option::<session::Session>::None));

            // System tray: click to toggle the bar; menu to open main / quit
            let open_item = tauri::menu::MenuItem::with_id(
                app, "open", "Open Owlie.ai", true, None::<&str>,
            )?;
            let quit_item = tauri::menu::MenuItem::with_id(
                app, "quit", "Quit", true, None::<&str>,
            )?;
            let menu = tauri::menu::Menu::with_items(app, &[&open_item, &quit_item])?;
            let _tray = TrayIconBuilder::with_id("owlie-tray")
                .tooltip("Owlie.ai — AI Meeting Companion")
                .icon(app.default_window_icon().cloned().unwrap())
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_menu_event(|app, event| {
                    match event.id().0.as_str() {
                        "open" => {
                            let _ = show_toggle(app);
                            let _ = show_main(app);
                        }
                        "quit" => app.exit(0),
                        _ => {}
                    }
                })
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        button_state: MouseButtonState::Up,
                        ..
                    } = event
                    {
                        let _ = show_toggle(tray.app_handle());
                    }
                })
                .build(app)?;

            // Toggle bar: dock bottom-center of the primary monitor, stay on top
            let toggle = app.get_webview_window("toggle-bar").expect("toggle-bar window");
            dock_toggle_bar(&toggle);
            let _ = toggle.show();

            // Main window stays hidden until the user opens it
            if let Some(main) = app.get_webview_window("main") {
                let _ = main.set_decorations(true);
                let _ = main.set_title("Owlie.ai");
            }

            Ok(())
        })
        .on_window_event(|window, event| {
            if matches!(window.label(), "main" | "toggle-bar") {
                if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                    api.prevent_close();
                    let _ = hide_windows(window.app_handle(), window.label());
                }
            }
        })
        .invoke_handler(tauri::generate_handler![
            open_main_window,
            open_toggle_bar,
            hide_main_window,
            start_capture,
            pause_capture,
            resume_capture,
            stop_capture,
            capture_status,
            list_input_devices,
            list_sessions,
            upload::upload_session,
            upload::login,
            oauth::google_login,
            oauth::cancel_google_login,
            upload::logout,
            upload::auth_status,
            upload::meeting_data,
            live::live_update,
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}

/// Sessions live under the OS app-data dir; the dir name is created by tauri.
fn sessions_dir(app: &tauri::AppHandle) -> std::path::PathBuf {
    app.path()
        .app_data_dir()
        .unwrap_or_else(|_| std::path::PathBuf::from("."))
        .join("sessions")
}

#[tauri::command]
fn start_capture(
    app: tauri::AppHandle,
    state: tauri::State<std::sync::Mutex<Option<session::Session>>>,
    loopback_name: Option<String>,
    mic_name: Option<String>,
    live_ai: Option<bool>,
) -> Result<session::CaptureInfo, String> {
    let mut guard = state.lock().map_err(|_| "session state poisoned".to_string())?;
    if guard.is_some() {
        return Err("a capture session is already active".into());
    }
    let dir = sessions_dir(&app);
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let s = session::start_capture(
        &dir,
        loopback_name.as_deref(),
        mic_name.as_deref(),
        if live_ai == Some(true) { Some(upload::load_auth(&app)?.email) } else { None },
    )?;
    let info = s.info();
    *guard = Some(s);
    Ok(info)
}

#[tauri::command]
fn pause_capture(state: tauri::State<std::sync::Mutex<Option<session::Session>>>) -> Result<(), String> {
    let mut g = state.lock().map_err(|_| "session state poisoned".to_string())?;
    g.as_mut()
        .ok_or("no active capture session")?
        .pause();
    Ok(())
}

#[tauri::command]
fn resume_capture(state: tauri::State<std::sync::Mutex<Option<session::Session>>>) -> Result<(), String> {
    let mut g = state.lock().map_err(|_| "session state poisoned".to_string())?;
    let s = g.as_mut().ok_or("no active capture session")?;
    s.resume();
    Ok(())
}

#[tauri::command]
fn stop_capture(state: tauri::State<std::sync::Mutex<Option<session::Session>>>) -> Result<session::SessionSummary, String> {
    let mut g = state.lock().map_err(|_| "session state poisoned".to_string())?;
    let s = g.as_mut().ok_or("no active capture session")?;
    let summary = s.summary();
    // Keep the session in state if the worker hit a disk error: its dir
    // lacks a DONE marker, so list_sessions reports it "interrupted".
    s.stop()?;
    *g = None;
    Ok(summary)
}

#[tauri::command]
fn capture_status(state: tauri::State<std::sync::Mutex<Option<session::Session>>>) -> Result<Option<session::SessionStatus>, String> {
    let g = state.lock().map_err(|_| "session state poisoned".to_string())?;
    Ok(g.as_ref().map(|s| s.status()))
}

#[tauri::command]
fn list_input_devices() -> Vec<session::DeviceInfo> {
    session::list_input_devices()
}

#[tauri::command]
fn list_sessions(app: tauri::AppHandle) -> Result<Vec<session::SessionStatus>, String> {
    let dir = sessions_dir(&app);
    if !dir.exists() {
        return Ok(Vec::new());
    }
    session::list_sessions(&dir).map_err(|e| e.to_string())
}

/// Dock the toggle bar at the bottom-center of the primary monitor.
fn dock_toggle_bar(window: &tauri::WebviewWindow) {
    let monitor = window
        .primary_monitor()
        .ok()
        .flatten()
        .or_else(|| window.current_monitor().ok().flatten());
    if let Some(monitor) = monitor {
        let size = window.outer_size().unwrap_or(tauri::PhysicalSize::new(584, 96));
        let area = monitor.work_area();
        let x = area.position.x + (area.size.width as i32 - size.width as i32) / 2;
        let y = area.position.y + area.size.height as i32 - size.height as i32 - 4;
        let _ = window.set_position(tauri::PhysicalPosition::new(x, y));
        let _ = window.set_always_on_top(true);
        let _ = window.set_skip_taskbar(true);
        let _ = window.set_resizable(false);
        let _ = window.set_decorations(false);
        // ponytail: transparency + no-taskbar are declared in tauri.conf.json;
        // set here too in case the window is recreated at runtime
        let _ = window.set_shadow(false);
    }
}

fn show_toggle(app: &tauri::AppHandle) -> Result<(), tauri::Error> {
    if let Some(t) = app.get_webview_window("toggle-bar") {
        t.show()?;
        dock_toggle_bar(&t);
    }
    Ok(())
}

fn show_main(app: &tauri::AppHandle) -> Result<(), String> {
    let window = app.get_webview_window("main").ok_or("Main window unavailable")?;
    // Check before show(), which can change the reported state on Windows.
    if window.is_minimized().map_err(|e| e.to_string())? {
        window.unminimize().map_err(|e| e.to_string())?;
    }
    // Restore a workspace dragged mostly off screen without moving a usable one.
    if let (Ok(Some(monitor)), Ok(pos), Ok(size)) =
        (window.current_monitor(), window.outer_position(), window.outer_size())
    {
        let area = monitor.work_area();
        let right = area.position.x + area.size.width as i32;
        let bottom = area.position.y + area.size.height as i32;
        if pos.y < area.position.y - 16 || pos.y + size.height as i32 / 2 > bottom
            || pos.x + size.width as i32 / 2 < area.position.x
            || pos.x + size.width as i32 / 2 > right
        {
            let _ = window.center();
        }
    }
    window.show().map_err(|e| e.to_string())?;
    window.set_focus().map_err(|e| e.to_string())
}

#[tauri::command]
fn open_main_window(app: tauri::AppHandle) -> Result<(), String> {
    show_main(&app)
}

#[tauri::command]
fn open_toggle_bar(app: tauri::AppHandle) -> Result<(), tauri::Error> {
    show_toggle(&app)
}

#[tauri::command]
fn hide_main_window(app: tauri::AppHandle) -> Result<(), tauri::Error> {
    hide_windows(&app, "main")
}

fn close_targets(label: &str, recording: bool) -> &'static [&'static str] {
    match (label, recording) {
        ("main", false) => &["toggle-bar", "main"],
        ("main", true) => &["main"],
        ("toggle-bar", false) => &["toggle-bar"],
        _ => &[],
    }
}

fn hide_windows(app: &tauri::AppHandle, label: &str) -> Result<(), tauri::Error> {
    if label == "main" {
        oauth::cancel_google_login();
    }
    // Keep recording controls visible during capture, pause and device transitions.
    let state = app.state::<std::sync::Mutex<Option<session::Session>>>();
    let recording = state.try_lock().map(|s| s.is_some()).unwrap_or(true);
    for target in close_targets(label, recording) {
        if let Some(window) = app.get_webview_window(target) {
            window.hide()?;
        }
    }
    Ok(())
}

#[cfg(test)]
mod window_tests {
    use super::close_targets;

    #[test]
    fn closing_idle_dashboard_hides_both_windows() {
        assert_eq!(close_targets("main", false), &["toggle-bar", "main"]);
        assert_eq!(close_targets("toggle-bar", false), &["toggle-bar"]);
    }

    #[test]
    fn recording_controls_cannot_be_closed_during_capture_or_pause() {
        assert_eq!(close_targets("main", true), &["main"]);
        assert!(close_targets("toggle-bar", true).is_empty());
    }
}
