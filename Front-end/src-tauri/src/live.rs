//! Isolated per-recording assistant. Only the recording thread can submit PCM.
use base64::Engine;
use serde_json::{Value, json};
use std::io::{self, BufRead, BufReader, Write};
use std::process::{Command, Stdio};
use std::sync::{Arc, Mutex, mpsc};
use tauri::Manager;

enum Input {
    Audio {
        system: bool,
        ms: u64,
        rate: u32,
        channels: u16,
        pcm: Vec<i16>,
    },
    Question(String),
}

#[derive(Default)]
struct Output {
    ready: bool,
    failed: bool,
    voices: bool,
    notes: bool,
    rows: Vec<Value>,
    highlights: Value,
    answer: Option<Value>,
}

type Shared = Arc<Mutex<Output>>;

pub struct Live {
    owner: String,
    tx: mpsc::SyncSender<Input>,
    output: Shared,
    dropped: Arc<std::sync::atomic::AtomicUsize>,
}

pub struct Feed {
    tx: mpsc::SyncSender<Input>,
    dropped: Arc<std::sync::atomic::AtomicUsize>,
    buffers: [Vec<i16>; 2],
    skip_system: bool,
}

impl Feed {
    // Cut at a quiet boundary when possible. Never stall or modify the encrypted writer.
    pub fn push(
        &mut self,
        i: usize,
        end_frames: u64,
        rate: u32,
        channels: u16,
        pcm: &[i16],
        flush: bool,
    ) {
        if i == 0 && self.skip_system {
            return;
        }
        let b = &mut self.buffers[i];
        b.extend_from_slice(pcm);
        let frames = b.len() as u64 / channels as u64;
        let quiet = pcm.iter().all(|x| x.unsigned_abs() < 200);
        if frames == 0 || (!flush && frames < rate as u64 * (if quiet { 3 } else { 6 })) {
            return;
        }
        // Match the worker's 0.003 amplitude gate before allocating a queue slot.
        // Keep the full clock, including silence, in end_frames and on disk.
        if b.iter().all(|s| s.unsigned_abs() <= 98) {
            b.clear();
            return;
        }
        let packet = Input::Audio {
            system: i == 0,
            ms: (end_frames - frames) * 1000 / rate as u64,
            rate,
            channels,
            pcm: std::mem::take(b),
        };
        if self.tx.try_send(packet).is_err() {
            self.dropped
                .fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        }
    }
}

pub fn start(owner: String, skip_system: bool) -> (Live, Feed) {
    let (tx, rx) = mpsc::sync_channel(12);
    let dropped = Arc::new(std::sync::atomic::AtomicUsize::new(0));
    let output = Shared::default();
    let feed = Feed {
        tx: tx.clone(),
        dropped: dropped.clone(),
        buffers: Default::default(),
        skip_system,
    };
    let weak = Arc::downgrade(&output);
    let _ = std::thread::Builder::new()
        .name("owlie-live".into())
        .spawn(move || {
            if run(rx, &weak).is_err() {
                if let Some(state) = weak.upgrade() {
                    state.lock().unwrap().failed = true;
                }
            }
        })
        .map_err(|_| output.lock().unwrap().failed = true);
    (
        Live {
            owner,
            tx,
            output,
            dropped,
        },
        feed,
    )
}

fn run(rx: mpsc::Receiver<Input>, output: &std::sync::Weak<Mutex<Output>>) -> io::Result<()> {
    let mut command = Command::new("docker");
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000);
    }
    // No API tokens, host directories, network, Docker logs or audio files.
    let mut child = command
        .args([
            "--context",
            "desktop-linux",
            "run",
            "--rm",
            "-i",
            "--pull",
            "never",
            "--network",
            "none",
            "--log-driver",
            "none",
            "-v",
            "owlie_models:/models:ro",
            "owlie-live:local",
        ])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()?;
    let result = (|| {
        let mut stdin = child.stdin.take().unwrap();
        let mut lines = BufReader::new(child.stdout.take().unwrap()).lines();
        let mut read = || -> io::Result<Value> {
            let line = lines.next().ok_or(io::ErrorKind::UnexpectedEof)??;
            Ok(serde_json::from_str(&line)?)
        };
        let ready = read()?;
        if let Some(state) = output.upgrade() {
            let mut o = state.lock().unwrap();
            o.ready = ready["ready"] == true;
            o.notes = ready["notes"] == true;
            o.voices = ready["voices"] == true;
        }
        for input in rx {
            if output.strong_count() == 0 {
                break;
            }
            let payload = match input {
                Input::Question(question) => json!({"question":question}),
                Input::Audio {
                    system,
                    ms,
                    rate,
                    channels,
                    pcm,
                } => {
                    let bytes: Vec<u8> = pcm.iter().flat_map(|s| s.to_le_bytes()).collect();
                    json!({"system":system, "ms":ms, "rate":rate, "channels":channels,
                        "pcm":base64::engine::general_purpose::STANDARD.encode(bytes)})
                }
            };
            writeln!(stdin, "{payload}")?;
            loop {
                let mut event = read()?;
                if event["done"] == true {
                    break;
                }
                let Some(state) = output.upgrade() else {
                    return Ok(());
                };
                let mut o = state.lock().unwrap();
                if event["answer"].is_array() {
                    o.answer = Some(event["answer"].take());
                    break;
                }
                if event["row"].is_object() {
                    o.rows.push(event["row"].take());
                    o.highlights = event;
                }
            }
        }
        Ok(())
    })();
    let _ = child.wait();
    result
}

#[tauri::command]
pub fn live_update(
    app: tauri::AppHandle,
    window: tauri::WebviewWindow,
    session_id: String,
    after: usize,
    question: Option<String>,
) -> Result<Value, String> {
    if window.label() != "main" {
        return Err("Open the dashboard.".into());
    }
    let state = app.state::<Mutex<Option<crate::session::Session>>>();
    let guard = state.lock().map_err(|_| "Session unavailable")?;
    let Some(session) = guard.as_ref() else {
        return Ok(Value::Null);
    };
    let Some(live) = &session.live else {
        return Ok(Value::Null);
    };
    live.snapshot(
        &crate::upload::load_auth(&app)?.email,
        &session.id,
        session.paused,
        session.meta.sys_is_loopback,
        &session_id,
        after,
        question,
    )
}

impl Live {
    fn snapshot(
        &self,
        account: &str,
        id: &str,
        paused: bool,
        system: bool,
        cursor_id: &str,
        after: usize,
        question: Option<String>,
    ) -> Result<Value, String> {
        if account != self.owner {
            return Ok(Value::Null);
        }
        let mut o = self.output.lock().map_err(|_| "Live view unavailable")?;
        let same = id == cursor_id;
        if let Some(q) = question {
            if !same || !o.notes || o.failed || q.trim().is_empty() || q.len() > 1200 {
                return Err("Question unavailable.".into());
            }
            self.tx
                .try_send(Input::Question(q))
                .map_err(|_| "Live assistant busy. Try again.")?;
            o.answer = None;
        }
        let from = if same && after <= o.rows.len() {
            after
        } else {
            0
        };
        Ok(
            json!({"id":id, "ready":o.ready, "failed":o.failed, "notes":o.notes, "voices":o.voices,
        "rows":&o.rows[from..], "from":from, "highlights":o.highlights, "answer":o.answer,
        "paused":paused, "system":system,
        "dropped":self.dropped.load(std::sync::atomic::Ordering::Relaxed)}),
        )
    }
}

#[cfg(test)]
#[path = "live_replay.rs"]
mod replay;

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn snapshots_isolate_accounts_sessions_and_questions() {
        let (tx, rx) = mpsc::sync_channel(1);
        let live = Live {
            owner: "owner".into(),
            tx,
            output: Shared::default(),
            dropped: Default::default(),
        };
        let snapshot = |account, cursor, after, ask: bool| {
            live.snapshot(
                account,
                "current",
                true,
                true,
                cursor,
                after,
                ask.then(|| "What changed?".into()),
            )
        };
        {
            let mut state = live.output.lock().unwrap();
            state.ready = true;
            state.rows = vec![json!({"text":"first"}), json!({"text":"second"})];
        }
        assert!(snapshot("other", "current", 0, true).unwrap().is_null());
        assert!(snapshot("owner", "current", 0, true).is_err()); // no notes model
        live.output.lock().unwrap().notes = true;
        assert!(snapshot("owner", "previous", 1, true).is_err());
        assert!(rx.try_recv().is_err());
        let fresh = snapshot("owner", "previous", 2, false).unwrap();
        assert_eq!(fresh["from"], 0);
        assert_eq!(fresh["rows"].as_array().unwrap().len(), 2);
        let next = snapshot("owner", "current", 1, true).unwrap();
        assert_eq!(next["paused"], true);
        assert_eq!(next["rows"], json!([{"text":"second"}]));
        assert!(matches!(rx.try_recv(), Ok(Input::Question(_))));
        live.output.lock().unwrap().failed = true;
        assert!(snapshot("owner", "current", 2, true).is_err());
        assert_eq!(
            snapshot("owner", "current", 2, false).unwrap()["failed"],
            true
        );
    }
    #[test]
    #[ignore = "requires Docker Desktop and cached live models"]
    fn offline_inference_protocol() {
        let output = Shared::default();
        let (tx, rx) = mpsc::sync_channel(2);
        tx.send(Input::Audio {
            system: true,
            ms: 0,
            rate: 16000,
            channels: 1,
            pcm: vec![0; 48000],
        })
        .unwrap();
        tx.send(Input::Question("What was decided?".into()))
            .unwrap();
        drop(tx);
        run(rx, &Arc::downgrade(&output)).unwrap();
        let state = output.lock().unwrap();
        assert!(state.ready && state.notes && state.voices);
        assert!(state.rows.is_empty());
        assert_eq!(state.answer, Some(json!([])));
    }
    #[test]
    fn bounded_feed_is_frame_timed_and_skips_duplicate_default_input() {
        let (tx, rx) = mpsc::sync_channel(1);
        let mut f = Feed {
            tx,
            dropped: Default::default(),
            buffers: Default::default(),
            skip_system: true,
        };
        f.push(0, 3000, 1000, 2, &[0; 6000], false);
        assert!(rx.try_recv().is_err());
        f.push(1, 3000, 1000, 2, &[0; 6000], false);
        assert!(rx.try_recv().is_err());
        f.push(1, 6000, 1000, 2, &[150; 6000], false);
        f.push(1, 6500, 1000, 2, &[150; 1000], true);
        assert_eq!(f.dropped.load(std::sync::atomic::Ordering::Relaxed), 1);
        assert!(matches!(
            rx.try_recv(),
            Ok(Input::Audio {
                ms: 3000,
                system: false,
                ..
            })
        ));
        assert!(f.buffers[1].is_empty());
    }
}
