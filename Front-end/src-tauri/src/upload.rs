//! Session upload pipeline: register meeting → presigned multipart parts →
//! complete → verify. Retries + resume via `upload_state.json` in the session
//! dir, so an app restart continues where it left off (last good part).
//!
//! Local session files are kept after a successful upload (retention policy
//! is Phase 6). Signing in happens via `login`/`logout` (main window); the
//! user's Supabase JWT is stored at the app-data dir as `auth.json`.
use std::collections::BTreeMap;
use std::fs;
use std::path::Path;
use std::time::Duration;

use base64::Engine;
use reqwest::Client;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use tauri::{Emitter, Manager};

use crate::session::Meta;

/// 8 MiB parts — matches the backend's documented default.
const PART_SIZE: u64 = 8 * 1024 * 1024;

#[derive(Serialize, Deserialize, Clone)]
pub struct Account {
    email: String,
}

#[derive(Serialize, Deserialize)]
pub struct AuthInfo {
    pub email: String,
    pub access_token: String,
}

#[derive(Serialize, Clone)]
pub struct UploadProgress {
    pub track: String,
    pub part: u32,
    pub parts: u32,
    /// Overall percent across both tracks (0–100).
    pub percent: u32,
}

#[derive(Serialize, Clone)]
pub struct UploadResult {
    pub meeting_id: String,
    pub session_dir: String,
    pub tracks: Vec<String>,
}

/// Persisted resume state: `upload_state.json` inside the session dir.
#[derive(Serialize, Deserialize, Default)]
struct UploadState {
    meeting_id: Option<String>,
    /// recording id per track, filled after registration.
    recording_ids: BTreeMap<String, String>,
    uploads: BTreeMap<String, TrackUpload>,
}

#[derive(Serialize, Deserialize)]
struct TrackUpload {
    upload_id: String,
    parts: u32,
    etags: BTreeMap<u32, String>,
}

impl TrackUpload {
    fn needs_part(&self, part: u32) -> bool {
        !self.etags.contains_key(&part)
    }
}

#[test]
fn fresh_and_resumed_parts() {
    let mut track = TrackUpload { upload_id: String::new(), parts: 2, etags: BTreeMap::new() };
    assert!(track.needs_part(1));
    track.etags.insert(1, "synthetic".to_string());
    assert!(!track.needs_part(1));
    assert!(track.needs_part(2));
}

fn auth_path(app: &tauri::AppHandle) -> std::path::PathBuf {
    app.path()
        .app_data_dir()
        .unwrap_or_else(|_| std::path::PathBuf::from("."))
        .join("auth.json")
}

pub(crate) fn api_base(app: &tauri::AppHandle) -> String {
    // ponytail: dev default; a settings screen (Phase 4) will let this point
    // at the deployed backend.
    let p = app
        .path()
        .app_data_dir()
        .unwrap_or_else(|_| std::path::PathBuf::from("."))
        .join("settings.json");
    if let Ok(s) = fs::read_to_string(&p) {
        #[derive(Deserialize)]
        struct S {
            api_base: Option<String>,
        }
        if let Ok(v) = serde_json::from_str::<S>(&s) {
            if let Some(b) = v.api_base {
                return b;
            }
        }
    }
    "http://127.0.0.1:8000".to_string()
}

pub(crate) fn load_auth(app: &tauri::AppHandle) -> Result<AuthInfo, String> {
    let p = auth_path(app);
    let raw = fs::read_to_string(&p).map_err(|_| "not signed in".to_string())?;
    serde_json::from_str(&raw).map_err(|e| format!("corrupt auth.json: {e}"))
}

fn state_path(dir: &Path) -> std::path::PathBuf {
    dir.join("upload_state.json")
}

fn load_state(dir: &Path) -> Result<UploadState, String> {
    match fs::read(state_path(dir)) {
        Ok(bytes) => serde_json::from_slice(&bytes).map_err(|_| "Invalid resume data. Local recording retained.".into()),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(UploadState::default()),
        Err(_) => Err("Cannot read upload state. Local recording retained.".into()),
    }
}

fn save_state(dir: &Path, state: &UploadState) -> Result<(), String> {
    let temp = dir.join("upload_state.tmp");
    let bytes = serde_json::to_vec(state).map_err(|_| "Cannot serialize upload state")?;
    fs::write(&temp, bytes).and_then(|_| fs::rename(temp, state_path(dir)))
        .map_err(|_| "Cannot save upload progress. Local recording retained.".into())
}

fn verify_completion(response: &serde_json::Value, size: u64) -> Result<(), String> {
    if response["upload_status"] != "uploaded" || response["verified_size"].as_u64() != Some(size) {
        return Err("Upload size could not be verified. Local recording retained.".into());
    }
    Ok(())
}

fn sha256_file(path: &Path) -> Result<String, String> {
    use std::io::Read;
    let mut f = fs::File::open(path).map_err(|e| e.to_string())?;
    let mut hash = Sha256::new();
    let mut buf = [0u8; 64 * 1024];
    loop {
        match f.read(&mut buf) {
            Ok(0) => break,
            Ok(n) => hash.update(&buf[..n]),
            Err(e) => return Err(e.to_string()),
        }
    }
    Ok(format!("{:x}", hash.finalize()))
}

fn iso_utc(ms: u64) -> String {
    // ponytail: manual RFC3339 — no chrono dep for one timestamp.
    let s = ms / 1000;
    let (y, mo, d) = civil_from_days(s as i64 / 86_400);
    let rem = s % 86_400;
    format!(
        "{:04}-{:02}-{:02}T{:02}:{:02}:{:02}Z",
        y,
        mo,
        d,
        rem / 3600,
        (rem % 3600) / 60,
        rem % 60
    )
}

/// Howard Hinnent's civil-from-days.
fn civil_from_days(z: i64) -> (i64, u32, u32) {
    let z = z + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 36_5240) / 365;
    let y = yoe + era * 400;
    let doy = doe - yoe * 365 + yoe / 4 - yoe / 100;
    let mp = (5 * doy + 2) / 153;
    let d = (doy - (153 * mp + 2) / 5 + 1) as u32;
    let m = if mp < 10 { mp + 3 } else { mp - 9 } as u32;
    let y = if m <= 2 { y + 1 } else { y };
    (y, m, d)
}

/// PUT one part, retrying with backoff. Returns the S3 ETag.
async fn put_part(client: &Client, url: &str, bytes: &[u8]) -> Result<String, String> {
    let mut attempt = 0;
    let mut delay = Duration::from_secs(1);
    loop {
        attempt += 1;
        match client
            .put(url)
            .body(bytes.to_vec())
            .timeout(Duration::from_secs(600))
            .send()
            .await
        {
            Ok(r) if r.status().is_success() => {
                return r
                    .headers()
                    .get("ETag")
                    .and_then(|v| v.to_str().ok())
                    .map(|v| v.trim_matches('"'))
                    .filter(|v| !v.is_empty())
                    .map(str::to_owned)
                    .ok_or_else(|| "Storage did not confirm this part.".into());
            }
            Ok(r) => return Err(format!("part PUT failed: {}", r.status())),
            Err(e) if attempt < 3 => {
                tokio::time::sleep(delay).await;
                delay *= 2;
                let _ = e;
            }
            Err(_) => return Err(format!("part PUT failed after {attempt} tries")),
        }
    }
}

/// Register the meeting; returns (meeting_id, recording_id per track).
async fn register_meeting(
    client: &Client,
    api: &str,
    token: &str,
    dir: &Path,
    meta: &Meta,
    key_b64: &str,
) -> Result<(String, BTreeMap<String, String>), String> {
    let duration_ms = meta
        .ended_at
        .map(|e| e.saturating_sub(meta.started_at) - meta.paused_ms)
        .unwrap_or(0);

    let mut tracks = Vec::new();
    for (track, file, tm) in [
        ("system", "sys.bin", &meta.sys),
        ("mic", "mic.bin", &meta.mic),
    ] {
        let p = dir.join(file);
        tracks.push(serde_json::json!({
            "track": track,
            "file": file,
            "sample_rate": tm.sample_rate,
            "channels": tm.channels,
            "format": tm.format,
            "duration_ms": duration_ms,
            "size_bytes": fs::metadata(&p).map(|m| m.len()).unwrap_or(0),
            "sha256": sha256_file(&p).unwrap_or_default(),
            "key": key_b64,
        }));
    }
    let body = serde_json::json!({
        "session_id": meta.id,
        "title": format!("Meeting {}", iso_utc(meta.started_at)),
        "source_app": "owlie-desktop",
        "started_at": iso_utc(meta.started_at),
        "ended_at": meta.ended_at.map(iso_utc).unwrap_or_else(|| iso_utc(meta.started_at)),
        "tracks": tracks,
    });
    let resp = client
        .post(format!("{api}/api/v1/meetings"))
        .bearer_auth(token)
        .json(&body)
        .send()
        .await
        .map_err(|e| format!("register meeting: {e}"))?;
    let status = resp.status();
    let v: serde_json::Value = resp.json().await.unwrap_or_default();
    if !status.is_success() {
        return Err(format!("register meeting: {status}"));
    }
    let id = v
        .get("id")
        .and_then(|x| x.as_str())
        .ok_or("no meeting id in response")?
        .to_string();
    let recs: BTreeMap<String, String> = v
        .get("recordings")
        .and_then(|r| r.as_array())
        .map(|arr| {
            arr.iter()
                .filter_map(|r| {
                    let name = r.get("track")?.as_str()?;
                    let rid = r.get("id")?.as_str()?;
                    Some((name.to_string(), rid.to_string()))
                })
                .collect()
        })
        .unwrap_or_default();
    Ok((id, recs))
}

async fn plan(
    client: &Client,
    api: &str,
    token: &str,
    recording_id: &str,
    upload_id: &str,
) -> Result<serde_json::Value, String> {
    let resp = client
        .post(format!("{api}/api/v1/recordings/{recording_id}/upload-plan"))
        .bearer_auth(token)
        .json(&serde_json::json!({
            "part_size": PART_SIZE,
            "upload_id": if upload_id.is_empty() { serde_json::Value::Null } else { serde_json::json!(upload_id) },
        }))
        .send()
        .await
        .map_err(|e| format!("upload-plan: {e}"))?;
    let status = resp.status();
    let v: serde_json::Value = resp.json().await.unwrap_or_default();
    if !status.is_success() {
        return Err(format!("upload-plan: {status} {v}"));
    }
    Ok(v)
}

/// Upload a finalized session dir. Resume-safe: reloads persisted state and
/// skips already-completed parts. Emits `upload-progress` while working.
#[tauri::command]
pub async fn upload_session(app: tauri::AppHandle, dir: String) -> Result<UploadResult, String> {
    let auth = load_auth(&app)?;
    transfer(dir, auth, api_base(&app), |progress| {
        let _ = app.emit("upload-progress", progress);
    }).await
}

async fn transfer(dir: String, auth: AuthInfo, api: String, progress: impl Fn(UploadProgress)) -> Result<UploadResult, String> {
    let dirp = Path::new(&dir);
    if !dirp.join("DONE").exists() {
        return Err("session is not finalized (no DONE marker)".into());
    }
    let client = Client::new();

    let meta: Meta = serde_json::from_slice(
        &fs::read(dirp.join("meta.json")).map_err(|e| format!("read meta.json: {e}"))?,
    )
    .map_err(|e| format!("parse meta.json: {e}"))?;
    let key_b64 = base64::engine::general_purpose::STANDARD
        .encode(fs::read(dirp.join("key")).map_err(|e| format!("read key: {e}"))?);

    let mut out = load_state(dirp)?;
    let mut result_tracks = Vec::new();
    // Total parts = per-track ceil (each file uploads its own parts).
    let ceil_parts = |p: &Path| {
        (p.metadata().map(|m| m.len()).unwrap_or(0) + PART_SIZE - 1) / PART_SIZE
    };
    let total_parts =
        (ceil_parts(&dirp.join("sys.bin")) + ceil_parts(&dirp.join("mic.bin"))).max(1);
    let mut done_parts = 0u64;

    for (track, file, _tm) in [
        ("system", "sys.bin", &meta.sys),
        ("mic", "mic.bin", &meta.mic),
    ] {
        // Register once (or reuse the persisted meeting id after a restart).
        if out.meeting_id.is_none() {
            let (mid, recs) =
                register_meeting(&client, &api, &auth.access_token, dirp, &meta, &key_b64).await?;
            out.meeting_id = Some(mid);
            out.recording_ids = recs;
            save_state(dirp, &out)?;
        }
        let recording_id = out
            .recording_ids
            .get(track)
            .cloned()
            .ok_or("recording id missing for this track (re-register needed)")?;

        // Fetch the plan and initialize this track's upload record. The mutable
        // borrow of `out.uploads` is scoped so it drops before save_state(&out).
        let (_upload_id, parts, urls) = {
            let up = out
                .uploads
                .entry(track.to_string())
                .or_insert_with(|| TrackUpload {
                    upload_id: String::new(),
                    parts: 0,
                    etags: BTreeMap::new(),
                });
            let pv = plan(&client, &api, &auth.access_token, &recording_id, &up.upload_id)
                .await?;
            if pv.get("upload_status").and_then(|s| s.as_str()) == Some("uploaded") {
                let path = dirp.join(file);
                verify_completion(&pv, path.metadata().map_err(|e| e.to_string())?.len())?;
                done_parts += ceil_parts(&path);
                result_tracks.push(track.to_string());
                continue;
            }
            if up.upload_id.is_empty() {
                up.upload_id = pv
                    .get("upload_id")
                    .and_then(|x| x.as_str())
                    .unwrap_or_default()
                    .into();
                up.parts = pv.get("n_parts").and_then(|x| x.as_u64()).unwrap_or(1) as u32;
            }
            let urls: BTreeMap<String, String> = pv
                .get("urls")
                .and_then(|u| u.as_object())
                .map(|o| {
                    o.iter()
                        .filter_map(|(k, v)| v.as_str().map(|s| (k.clone(), s.to_string())))
                        .collect()
                })
                .unwrap_or_default();
            (up.upload_id.clone(), up.parts.max(1), urls)
        };
        save_state(dirp, &out)?;

        let data = fs::read(dirp.join(file)).map_err(|e| format!("read {file}: {e}"))?;
        let mut i = 1u32;
        while i <= parts {
            if out.uploads[track].needs_part(i) {
                let url = urls
                    .get(&i.to_string())
                    .ok_or_else(|| format!("no presigned URL for part {i}"))?;
                let start = ((i as u64 - 1) * PART_SIZE) as usize;
                let end = (((i as u64) * PART_SIZE).min(data.len() as u64)) as usize;
                if end <= start {
                    return Err(format!("part {i} out of bounds for {file}"));
                }
                let etag = put_part(&client, url, &data[start..end])
                    .await
                    .map_err(|e| format!("part {i}: {e}"))?;
                {
                    let up = out.uploads.get_mut(track).unwrap();
                    up.etags.insert(i, etag);
                }
                save_state(dirp, &out)?;
            }
            done_parts += 1;
            progress(
                UploadProgress {
                    track: track.into(),
                    part: i,
                    parts,
                    percent: ((done_parts * 100) / total_parts) as u32,
                },
            );
            i += 1;
        }

        // Complete this track's object (immutable reads; scoped so they drop).
        let (etag_map, up_id) = {
            let up = out.uploads.get(track).unwrap();
            let etag_map: serde_json::Map<String, serde_json::Value> = up
                .etags
                .iter()
                .map(|(n, e)| (n.to_string(), serde_json::Value::String(e.clone())))
                .collect();
            (etag_map, up.upload_id.clone())
        };
        let resp = client
            .post(format!("{api}/api/v1/recordings/{recording_id}/complete"))
            .bearer_auth(&auth.access_token)
            .json(&serde_json::json!({ "upload_id": up_id, "etags": etag_map }))
            .send()
            .await
            .map_err(|e| format!("complete: {e}"))?;
        let status = resp.status();
        let v: serde_json::Value = resp.json().await.unwrap_or_default();
        if !status.is_success() {
            return Err(format!("complete: {status}"));
        }
        verify_completion(&v, data.len() as u64)?;
        result_tracks.push(track.to_string());
    }

    Ok(UploadResult {
        meeting_id: out.meeting_id.clone().unwrap_or_default(),
        session_dir: dir,
        tracks: result_tracks,
    })
}

#[cfg(test)]
#[path = "upload_replay.rs"]
mod replay;

#[tauri::command]
pub async fn login(app: tauri::AppHandle, email: String, password: String) -> Result<Account, String> {
    let api = api_base(&app);
    let client = Client::new();
    let resp = client
        .post(format!("{api}/api/v1/auth/login"))
        .json(&serde_json::json!({ "email": email, "password": password }))
        .send()
        .await
        .map_err(|e| format!("backend unreachable at {api}: {e}"))?;
    let status = resp.status();
    let v: serde_json::Value = resp.json().await.map_err(|e| e.to_string())?;
    if !status.is_success() {
        return Err(format!(
            "login failed ({status}): {}",
            v.get("detail").and_then(|d| d.as_str()).unwrap_or("invalid credentials")
        ));
    }
    let auth = AuthInfo {
        email,
        access_token: v
            .get("access_token")
            .and_then(|t| t.as_str())
            .unwrap_or_default()
            .to_string(),
    };
    save_auth(&app, auth)
}

pub(crate) fn save_auth(app: &tauri::AppHandle, auth: AuthInfo) -> Result<Account, String> {
    let state = app.state::<std::sync::Mutex<Option<crate::session::Session>>>();
    let guard = state.lock().map_err(|_| "Session unavailable")?;
    if guard.is_some() {
        return Err("Stop recording before changing accounts.".into());
    }
    if auth.access_token.is_empty() || auth.email.is_empty() {
        return Err("no access token in login response".into());
    }
    let path = auth_path(&app);
    if let Some(dir) = path.parent() {
        fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    }
    fs::write(
        path,
        serde_json::to_string_pretty(&auth).map_err(|e| e.to_string())?,
    )
    .map_err(|e| e.to_string())?;
    Ok(Account { email: auth.email })
}

#[tauri::command]
pub fn logout(app: tauri::AppHandle) -> Result<bool, String> {
    let state = app.state::<std::sync::Mutex<Option<crate::session::Session>>>();
    let guard = state.lock().map_err(|_| "Session unavailable")?;
    if guard.is_some() {
        return Err("Stop recording before signing out.".into());
    }
    let p = auth_path(&app);
    if p.exists() {
        fs::remove_file(&p).map_err(|e| e.to_string())?;
    }
    Ok(true)
}

#[tauri::command]
pub fn auth_status(app: tauri::AppHandle) -> Result<Option<Account>, String> {
    Ok(load_auth(&app).ok().map(|auth| Account { email: auth.email }))
}


/// Keep the backend address and bearer token inside the native request.
#[tauri::command]
pub async fn meeting_data(
    app: tauri::AppHandle,
    meeting_id: Option<String>,
    resource: Option<String>,
    after: Option<i32>,
) -> Result<serde_json::Value, String> {
    let auth = load_auth(&app)?;
    let mut url = format!("{}/api/v1/meetings", api_base(&app));
    if let Some(id) = meeting_id {
        let id = uuid::Uuid::parse_str(&id).map_err(|_| "Invalid meeting")?;
        match resource.as_deref() {
            Some("transcript") => url.push_str(&format!("/{id}/transcript?limit=500&after={}", after.unwrap_or(-1))),
            Some("speakers") => url.push_str(&format!("/{id}/speakers")),
            _ => return Err("Unknown meeting view".into()),
        }
    }
    let resp = Client::new().get(url).bearer_auth(auth.access_token)
        .send().await.map_err(|_| "Cannot reach the meeting service")?;
    match resp.status().as_u16() {
        200 => resp.json().await.map_err(|_| "Unexpected meeting response".into()),
        401 => Err("Session expired. Please sign in again.".into()),
        _ => Err("Could not load meeting data. Please try again.".into()),
    }
}
