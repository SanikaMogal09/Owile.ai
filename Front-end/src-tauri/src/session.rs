//! Local capture session: dual-track WASAPI capture (system loopback + mic),
//! pause-aware timeline, chunked AES-GCM encrypted buffering, crash recovery.
//!
//! Layout per session (under the app data dir /sessions/<id>/):
//!   meta.json — session metadata (rates, statuses, timestamps in UTC ms)
//!   key       — 32-byte AES-256-GCM key for this session
//!   sys.bin   — encrypted chunked PCM (system loopback track)
//!   mic.bin   — encrypted chunked PCM (microphone track)
//!   DONE      — marker; absence means the session was interrupted (crash)
//!
//! cpal 0.15.3: opaque `Device`/`Stream`, device-side supported configs,
//! name-based device selection. `cpal::Stream` is not `Send` (WASAPI handles
//! are bound to their creating thread), so a worker thread creates and owns
//! the streams and does the file writing; `Session` holds only `Send` handles.
use std::fs::File;
use std::io::{ErrorKind, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc;
use std::sync::{mpsc::RecvTimeoutError, Arc, Mutex};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use aes_gcm::aead::{generic_array::GenericArray, Aead, KeyInit};
use aes_gcm::Aes256Gcm;
use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};
use serde::{Deserialize, Serialize};

/// Flush a chunk every FLUSH_SAMPLES samples (~43 ms at 48 kHz).
const FLUSH_SAMPLES: usize = 2048;

/// Common sample rates to prefer, most common first.
const PREFERRED_RATES: [u32; 5] = [48000, 44100, 44000, 32000, 16000];

#[derive(Clone, Copy)]
pub enum Track {
    Sys,
    Mic,
}

impl Track {
    fn idx(self) -> usize {
        matches!(self, Track::Mic) as usize
    }
}

/// Audio timeline: wall-clock elapsed minus time spent paused.
pub struct Timeline {
    t0: Instant,
    paused_ms: AtomicU64,
    pause_start: Mutex<Option<Instant>>,
}

impl Timeline {
    fn new() -> Self {
        Self {
            t0: Instant::now(),
            paused_ms: AtomicU64::new(0),
            pause_start: Mutex::new(None),
        }
    }

    /// Position on the audio timeline (ms), excluding paused time.
    /// Frozen while paused.
    pub fn position_ms(&self) -> u64 {
        let now: u64 = match *self.pause_start.lock().unwrap() {
            Some(p) => p.duration_since(self.t0).as_millis() as u64,
            None => self.t0.elapsed().as_millis() as u64,
        };
        now.saturating_sub(self.paused_ms.load(Ordering::SeqCst))
    }

    pub fn paused_total_ms(&self) -> u64 {
        self.paused_ms.load(Ordering::SeqCst)
    }

    pub fn pause(&self) {
        *self.pause_start.lock().unwrap() = Some(Instant::now());
    }

    pub fn resume(&self) {
        if let Some(p) = self.pause_start.lock().unwrap().take() {
            self.paused_ms.fetch_add(p.elapsed().as_millis() as u64, Ordering::SeqCst);
        }
    }
}

#[derive(Serialize, Deserialize, Clone)]
pub struct TrackMeta {
    pub sample_rate: u32,
    pub channels: u16,
    pub format: String,
}

#[derive(Serialize, Deserialize, Clone)]
pub struct Meta {
    pub id: String,
    /// Unix epoch millis, UTC
    pub started_at: u64,
    pub ended_at: Option<u64>,
    pub status: String,
    pub paused_ms: u64,
    /// Legacy recordings could use the default input instead of loopback.
    pub sys_is_loopback: bool,
    pub sys: TrackMeta,
    pub mic: TrackMeta,
}

#[derive(Serialize, Clone)]
pub struct CaptureInfo {
    pub session_id: String,
    pub session_dir: String,
    pub sys_sample_rate: u32,
    pub mic_sample_rate: u32,
}

#[derive(Serialize, Clone)]
pub struct SessionSummary {
    pub session_id: String,
    pub duration_ms: u64,
    pub session_dir: String,
}

#[derive(Serialize, Clone)]
pub struct SessionStatus {
    pub id: String,
    pub dir: String,
    pub started_at: u64,
    pub ended_at: Option<u64>,
    /// "recording" | "completed" | "interrupted" (crash recovery: no DONE marker)
    pub status: String,
}

#[derive(Serialize, Clone)]
pub struct DeviceInfo {
    pub name: String,
    pub is_loopback: bool,
}

/// How a capture track's input device is chosen. Resolved on the worker
/// thread, because `cpal::Device` is not Send.
#[derive(Clone)]
enum DeviceSpec {
    Playback,
    ByName(String),
    AutoLoopback,
    DefaultInput,
}

/// What the worker reports once both streams are running.
#[derive(Clone, Copy)]
struct TrackSetup {
    rate: u32,
    channels: u16,
}

enum Ctrl {
    Pause,
    Resume,
    Stop,
}

pub struct Session {
    pub live: Option<crate::live::Live>,
    pub paused: bool,
    pub id: String,
    pub dir: PathBuf,
    pub meta: Meta,
    timeline: Arc<Timeline>,
    ctrl: Mutex<Option<mpsc::Sender<Ctrl>>>,
    done: Option<mpsc::Receiver<Result<(), String>>>,
    worker: Option<std::thread::JoinHandle<()>>,
}

/// List input devices (on Windows, WASAPI loopback devices show up as inputs).
pub fn list_input_devices() -> Vec<DeviceInfo> {
    let host = cpal::default_host();
    let mut out = Vec::new();
    if let Ok(devs) = host.input_devices() {
        for d in devs {
            let name = d.name().unwrap_or_else(|_| "Unknown".into());
            let low = name.to_lowercase();
            out.push(DeviceInfo {
                name,
                is_loopback: low.contains("loopback") || low.contains("stereo mix"),
            });
        }
    }
    out
}

/// Find an input device by its exact name (stable across re-enumeration).
fn device_by_name(host: &cpal::Host, name: &str) -> Result<cpal::Device, String> {
    let devs = host.input_devices().map_err(|e| e.to_string())?;
    for d in devs {
        if d.name().ok().as_deref() == Some(name) {
            return Ok(d);
        }
    }
    Err(format!("audio device not found: {name}"))
}

fn is_loopback_name(name: &str) -> bool {
    let low = name.to_lowercase();
    low.contains("loopback") || low.contains("stereo mix")
}

fn auto_loopback(host: &cpal::Host) -> Option<cpal::Device> {
    host.input_devices()
        .ok()?
        .filter(|d| is_loopback_name(&d.name().unwrap_or_default()))
        .next()
}

fn resolve_device(host: &cpal::Host, spec: &DeviceSpec) -> Result<cpal::Device, String> {
    match spec {
        DeviceSpec::Playback => host.default_output_device().ok_or("no playback device found".into()),
        DeviceSpec::ByName(n) => device_by_name(host, n),
        DeviceSpec::AutoLoopback => {
            auto_loopback(host).ok_or_else(|| "no WASAPI loopback device found".into())
        }
        DeviceSpec::DefaultInput => {
            host.default_input_device()
                .ok_or_else(|| "no default input device found".into())
        }
    }
}

/// Pick an I16 PCM config (prefer mono at a common rate); fall back to any I16 config.
fn pick_i16_config(
    device: &cpal::Device,
) -> Result<(cpal::StreamConfig, TrackSetup), String> {
    let ranges: Vec<_> = device
        .supported_input_configs()
        .map_err(|e| e.to_string())?
        .collect();
    let range = ranges
        .iter()
        .find(|r| r.channels() == 1 && r.sample_format() == cpal::SampleFormat::I16)
        .or_else(|| {
            ranges
                .iter()
                .find(|r| r.sample_format() == cpal::SampleFormat::I16)
        })
        .ok_or("device has no supported I16 PCM config")?;
    let rate = PREFERRED_RATES
        .iter()
        .find(|&&cand| range.min_sample_rate().0 <= cand && cand <= range.max_sample_rate().0)
        .copied()
        .unwrap_or(range.min_sample_rate().0);
    let cfg = range
        .try_with_sample_rate(cpal::SampleRate(rate))
        .expect("rate within range")
        .config();
    Ok((
        cfg,
        TrackSetup {
            rate,
            channels: range.channels(),
        },
    ))
}

fn build_stream(
    device: &cpal::Device,
    cfg: &cpal::StreamConfig,
    track: Track,
    tx: mpsc::Sender<(Track, Vec<i16>)>,
    float: bool,
) -> Result<cpal::Stream, String> {
    if float {
        let stream = device.build_input_stream(cfg, move |data: &[f32], _| {
            let pcm = data.iter().map(|v| (v * 32768.0) as i16).collect();
            let _ = tx.send((track, pcm));
        }, |_| {}, None).map_err(|e| e.to_string())?;
        stream.play().map_err(|e| e.to_string())?;
        return Ok(stream);
    }
    // cpal 0.15: data callback first, error callback second, then a timeout.
    let stream = device
        .build_input_stream(
            cfg,
            move |data: &[i16], _info| {
                let _ = tx.send((track, data.to_vec()));
            },
            |err| eprintln!("owlie audio error: {err}"),
            None,
        )
        .map_err(|e| e.to_string())?;
    stream.play().map_err(|e| e.to_string())?;
    Ok(stream)
}

struct WorkerCfg {
    feed: Option<crate::live::Feed>,
    dir: PathBuf,
    key: [u8; 32],
    timeline: Arc<Timeline>,
    sys_spec: DeviceSpec,
    mic_spec: DeviceSpec,
    ctrl_rx: mpsc::Receiver<Ctrl>,
    ready_tx: mpsc::Sender<Result<[TrackSetup; 2], String>>,
    done_tx: mpsc::Sender<Result<(), String>>,
}

/// Owns the WASAPI streams (created and dropped only on this thread) and
/// writes the encrypted chunk files. Reports setup via `ready_tx`, and
/// reports the stop outcome via `done_tx` before exiting.
fn run_worker(cfg: WorkerCfg) {
    let WorkerCfg {
        mut feed,
        dir,
        key,
        timeline,
        sys_spec,
        mic_spec,
        ctrl_rx,
        ready_tx,
        done_tx,
    } = cfg;

    let host = cpal::default_host();
    let (sys_device, mic_device, sys_setup, mic_setup, sys_float, mic_float) = {
        let sd = match resolve_device(&host, &sys_spec) {
            Ok(d) => d,
            Err(e) => {
                let _ = ready_tx.send(Err(e));
                return;
            }
        };
        let md = match resolve_device(&host, &mic_spec) {
            Ok(d) => d,
            Err(e) => {
                let _ = ready_tx.send(Err(format!("mic track: {e}")));
                return;
            }
        };
        let setup = |device: &cpal::Device, output: bool| {
            if !output {
                if let Ok(pair) = pick_i16_config(device) { return Ok((pair, false)); }
            }
            let config = if output { device.default_output_config() } else { device.default_input_config() }
                .map_err(|e| e.to_string())?;
            let float = match config.sample_format() {
                cpal::SampleFormat::F32 => true,
                cpal::SampleFormat::I16 => false,
                _ => return Err("unsupported device format".to_string()),
            };
            let cfg = config.config();
            let info = TrackSetup { rate: cfg.sample_rate.0, channels: cfg.channels };
            Ok(((cfg, info), float))
        };
        let (sc, sys_float) = match setup(&sd, matches!(sys_spec, DeviceSpec::Playback)) {
            Ok(c) => c,
            Err(e) => {
                let _ = ready_tx.send(Err(format!("system track: {e}")));
                return;
            }
        };
        let (mc, mic_float) = match setup(&md, false) {
            Ok(c) => c,
            Err(e) => {
                let _ = ready_tx.send(Err(format!("mic track: {e}")));
                return;
            }
        };
        (sd, md, sc, mc, sys_float, mic_float)
    };

    let (tx, mut rx) = mpsc::channel::<(Track, Vec<i16>)>();
    let sys_stream = match build_stream(&sys_device, &sys_setup.0, Track::Sys, tx.clone(), sys_float) {
        Ok(s) => s,
        Err(e) => {
            let _ = ready_tx.send(Err(format!("system track: {e}")));
            return;
        }
    };
    let mic_stream = match build_stream(&mic_device, &mic_setup.0, Track::Mic, tx, mic_float) {
        Ok(s) => s,
        Err(e) => {
            let _ = ready_tx.send(Err(format!("mic track: {e}")));
            return;
        }
    };

    let setups = [
        TrackSetup {
            rate: sys_setup.1.rate,
            channels: sys_setup.1.channels,
        },
        TrackSetup {
            rate: mic_setup.1.rate,
            channels: mic_setup.1.channels,
        },
    ];
    if ready_tx.send(Ok(setups)).is_err() {
        // The caller (start_capture) already gave up; tear down and exit.
        return;
    }

    let mut files: Option<[File; 2]> = match (
        File::create(dir.join("sys.bin")),
        File::create(dir.join("mic.bin")),
    ) {
        (Ok(a), Ok(b)) => Some([a, b]),
        _ => None,
    };

    let mut bufs: [Vec<i16>; 2] = [Vec::new(), Vec::new()];
    let mut ctrs = [0u64; 2];
    let mut frame_counts = [0u64; 2];

    let mut paused = false;
    let outcome: Result<(), String> = 'capture: loop {
        match ctrl_rx.try_recv() {
            Ok(Ctrl::Pause) => {
                paused = true;
                timeline.pause();
                let _ = sys_stream.pause();
                let _ = mic_stream.pause();
                // Drain in-flight callbacks so no chunk straddles the pause.
                drain_audio(&mut rx, &mut bufs);
                if matches!(sys_spec, DeviceSpec::Playback) {
                    pad_playback(&mut bufs, &frame_counts, &setups, true);
                }
                if let Some(live) = &mut feed {
                    for i in 0..2 {
                        let end = frame_counts[i] + bufs[i].len() as u64 / setups[i].channels as u64;
                        live.push(i, end, setups[i].rate, setups[i].channels, &bufs[i], true);
                    }
                }
                if let Some(f) = &mut files {
                    if flush_files(f, &mut bufs, &mut ctrs, &mut frame_counts, &setups, &key)
                        .is_err()
                    {
                        break Err("disk write failed during pause; session stopped".into());
                    }
                }
                continue;
            }
            Ok(Ctrl::Resume) => {
                paused = false;
                while rx.try_recv().is_ok() {}
                timeline.resume();
                let _ = sys_stream.play();
                let _ = mic_stream.play();
                continue;
            }
            Ok(Ctrl::Stop) => {
                if !paused {
                    timeline.pause();
                    let _ = sys_stream.pause();
                    let _ = mic_stream.pause();
                    drain_audio(&mut rx, &mut bufs);
                    if matches!(sys_spec, DeviceSpec::Playback) {
                        pad_playback(&mut bufs, &frame_counts, &setups, true);
                    }
                }
                let ok = match &mut files {
                    Some(f) => {
                        flush_files(f, &mut bufs, &mut ctrs, &mut frame_counts, &setups, &key).is_ok()
                    }
                    None => false,
                };
                timeline.resume(); // fold the pending pause into paused_ms
                if ok {
                    break Ok(());
                } else {
                    break Err(if files.is_none() {
                        "could not open session audio files".to_string()
                    } else {
                        "disk write failed during stop; session stopped".to_string()
                    });
                }
            }
            Err(mpsc::TryRecvError::Disconnected) => {
                // ctrl sender dropped (Session lost without stop): flush and
                // exit; without a DONE marker this session is "interrupted".
                drain_audio(&mut rx, &mut bufs);
                if let Some(f) = &mut files {
                    let _ = flush_files(f, &mut bufs, &mut ctrs, &mut frame_counts, &setups, &key);
                }
                break Ok(());
            }
            Err(mpsc::TryRecvError::Empty) => {}
        }

        if files.is_none() {
            // Disk failed at open: wait for a control command rather than
            // pulling audio we can't store.
            std::thread::sleep(Duration::from_millis(50));
            continue;
        }

        match rx.recv_timeout(Duration::from_millis(50)) {
            Ok(_) if paused => continue,
            Ok((track, frames)) => {
                let i = track.idx();
                let b = &mut bufs[i];
                b.extend(frames);
                // WASAPI render endpoints may stop producing packets during silence.
                // Keep the playback timeline aligned with the pause-free microphone clock.
                if i == 1 && matches!(sys_spec, DeviceSpec::Playback) {
                    pad_playback(&mut bufs, &frame_counts, &setups, false);
                }
                for i in 0..2 {
                    if bufs[i].len() < FLUSH_SAMPLES { continue; }
                    let chunk = std::mem::take(&mut bufs[i]);
                    let f = files.as_mut().unwrap();
                    if append_chunk(&mut f[i], &key, &mut ctrs[i], i as u32 + 1, frame_counts[i] * 1000 / setups[i].rate as u64, &chunk).is_err() {
                        break 'capture Err("disk write failed; session stopped".into());
                    }
                    frame_counts[i] += chunk.len() as u64 / setups[i].channels as u64;
                    if let Some(live) = &mut feed {
                        live.push(i, frame_counts[i], setups[i].rate, setups[i].channels, &chunk, false);
                    }
                }
            }
            Err(RecvTimeoutError::Timeout) => {}
            Err(RecvTimeoutError::Disconnected) => {
                // All audio senders vanished: flush what remains and exit.
                if let Some(f) = &mut files {
                    let _ = flush_files(
                        f, &mut bufs, &mut ctrs, &mut frame_counts, &setups, &key,
                    );
                }
                break Ok(());
            }
        }
    };

    // Drop the audio receiver, report, then drop the streams (last use of
    // these non-Send values — they never leave this thread).
    drop(rx);
    let _ = done_tx.send(outcome);
}

fn pad_playback(bufs: &mut [Vec<i16>; 2], frames: &[u64; 2], setup: &[TrackSetup; 2], flush: bool) {
    let mic = frames[1] + bufs[1].len() as u64 / setup[1].channels as u64;
    let expected = mic * setup[0].rate as u64 / setup[1].rate as u64;
    let channels = setup[0].channels as usize;
    let actual = frames[0] + (bufs[0].len() / channels) as u64;
    let gap = expected.saturating_sub(actual);
    if flush || gap >= setup[0].rate as u64 / 4 {
        bufs[0].resize(bufs[0].len() + gap as usize * channels, 0);
    }
}

#[test]
fn playback_silence_uses_mic_frames_and_preserves_existing_stereo() {
    let setup = [TrackSetup { rate: 48000, channels: 2 }, TrackSetup { rate: 16000, channels: 1 }];
    let mut bufs = [vec![1, 2], vec![3; 1600]];
    pad_playback(&mut bufs, &[0, 0], &setup, false);
    assert_eq!(bufs[0], [1, 2]);
    pad_playback(&mut bufs, &[0, 0], &setup, true);
    assert_eq!(bufs[0].len(), 9600);
    assert_eq!(&bufs[0][..4], &[1, 2, 0, 0]);
}

/// Pull all currently-pending frames from the audio channel into the buffers.
fn drain_audio(rx: &mut mpsc::Receiver<(Track, Vec<i16>)>, bufs: &mut [Vec<i16>; 2]) {
    while let Ok((track, frames)) = rx.try_recv() {
        bufs[track.idx()].extend(frames);
    }
}

/// Write every remaining buffer as a final chunk for its track.
fn flush_files(
    files: &mut [File],
    bufs: &mut [Vec<i16>; 2],
    ctrs: &mut [u64; 2],
    frame_counts: &mut [u64; 2],
    setups: &[TrackSetup; 2],
    key: &[u8; 32],
) -> std::io::Result<()> {
    for i in 0..2 {
        let chunk = std::mem::take(&mut bufs[i]);
        if chunk.is_empty() {
            continue;
        }
        append_chunk(&mut files[i], key, &mut ctrs[i], i as u32 + 1, frame_counts[i] * 1000 / setups[i].rate as u64, &chunk)?;
        frame_counts[i] += chunk.len() as u64 / setups[i].channels as u64;
    }
    Ok(())
}

/// Start a capture session: spawns the worker thread that opens the
/// loopback + mic streams and writes the encrypted session files. Blocks
/// until the worker reports ready (or a setup error).
pub fn start_capture(
    base: &Path,
    sys_device_name: Option<&str>,
    mic_device_name: Option<&str>,
    live_owner: Option<String>,
) -> Result<Session, String> {
    let host = cpal::default_host();
    // cpal's WASAPI input stream on a render endpoint enables loopback.
    let (sys_spec, sys_is_loopback) = match sys_device_name {
        Some(n) => (DeviceSpec::ByName(n.to_string()), is_loopback_name(n)),
        None if cfg!(windows) && host.default_output_device().is_some() => (DeviceSpec::Playback, true),
        None => match auto_loopback(&host) {
            Some(_) => (DeviceSpec::AutoLoopback, true),
            None => return Err("No playback or loopback source. Check audio settings.".into()),
        },
    };
    let mic_spec = match mic_device_name {
        Some(n) => DeviceSpec::ByName(n.to_string()),
        None => DeviceSpec::DefaultInput,
    };

    let id = uuid::Uuid::new_v4().to_string();
    let dir = base.join(&id);
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;

    let key = random_key();
    let key_path = dir.join("key");
    std::fs::write(&key_path, key).map_err(|e| e.to_string())?;
    // ponytail: 0o600 shields other unix users; on Windows the upgrade path is a
    // per-user ACL or DPAPI-protected key. Fine for a single-user dev machine.
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(&key_path, std::fs::Permissions::from_mode(0o600));
    }

    let timeline = Arc::new(Timeline::new());
    let worker_timeline = timeline.clone();
    let worker_dir = dir.clone();
    let (live, feed) = match live_owner {
        Some(owner) => {
            let (live, feed) = crate::live::start(owner, !sys_is_loopback);
            (Some(live), Some(feed))
        }
        None => (None, None),
    };
    let (ctrl_tx, ctrl_rx) = mpsc::channel::<Ctrl>();
    let (ready_tx, ready_rx) = mpsc::channel::<Result<[TrackSetup; 2], String>>();
    let (done_tx, done_rx) = mpsc::channel::<Result<(), String>>();
    let worker = std::thread::Builder::new()
        .name("owlie-capture-worker".into())
        .spawn(move || {
            let cfg = WorkerCfg {
                feed,
                dir: worker_dir,
                key,
                timeline: worker_timeline,
                sys_spec,
                mic_spec,
                ctrl_rx,
                ready_tx,
                done_tx,
            };
            run_worker(cfg)
        })
        .map_err(|e| {
            let _ = std::fs::remove_dir_all(&dir);
            e.to_string()
        })?;

    // Wait for the worker to open both streams (or report a setup error).
    let setups = match ready_rx.recv() {
        Ok(r) => r,
        Err(_) => {
            let _ = worker.join();
            let _ = std::fs::remove_dir_all(&dir);
            return Err("capture worker died during startup".into());
        }
    };
    let setups = match setups {
        Ok(s) => s,
        Err(e) => {
            let _ = worker.join();
            let _ = std::fs::remove_dir_all(&dir);
            return Err(e);
        }
    };

    let meta = Meta {
        id: id.clone(),
        started_at: now_ms(),
        ended_at: None,
        status: "recording".into(),
        paused_ms: 0,
        sys_is_loopback,
        sys: TrackMeta {
            sample_rate: setups[0].rate,
            channels: setups[0].channels,
            format: "pcm16le".into(),
        },
        mic: TrackMeta {
            sample_rate: setups[1].rate,
            channels: setups[1].channels,
            format: "pcm16le".into(),
        },
    };
    let meta_json = match serde_json::to_vec_pretty(&meta) {
        Ok(j) => j,
        Err(e) => {
            drop(ctrl_tx);
            let _ = worker.join();
            let _ = std::fs::remove_dir_all(&dir);
            return Err(e.to_string());
        }
    };
    if std::fs::write(dir.join("meta.json"), meta_json).is_err() {
        drop(ctrl_tx);
        let _ = worker.join();
        let _ = std::fs::remove_dir_all(&dir);
        return Err("failed to write session metadata".into());
    }

    Ok(Session {
        live,
        paused: false,
        id,
        dir,
        meta,
        timeline,
        ctrl: Mutex::new(Some(ctrl_tx)),
        done: Some(done_rx),
        worker: Some(worker),
    })
}

impl Session {
    pub fn info(&self) -> CaptureInfo {
        CaptureInfo {
            session_id: self.id.clone(),
            session_dir: self.dir.to_string_lossy().into_owned(),
            sys_sample_rate: self.meta.sys.sample_rate,
            mic_sample_rate: self.meta.mic.sample_rate,
        }
    }

    pub fn pause(&mut self) {
        self.paused = true;
        let _ = self.ctrl.lock().unwrap().as_ref().map(|s| s.send(Ctrl::Pause));
    }

    pub fn resume(&mut self) {
        self.paused = false;
        let _ = self.ctrl.lock().unwrap().as_ref().map(|s| s.send(Ctrl::Resume));
    }

    /// Stop capturing, wait for the worker to flush and finish, and mark the
    /// session complete. Fails only if the worker hit a disk error; the
    /// session dir (without a DONE marker) is kept for crash recovery.
    pub fn stop(&mut self) -> Result<(), String> {
        let _ = self.ctrl.lock().unwrap().take().map(|s| s.send(Ctrl::Stop));
        let outcome = self.done.take().map(|r| r.recv().ok()).flatten();
        if let Some(w) = self.worker.take() {
            let _ = w.join();
        }
        match outcome {
            Some(Ok(())) => {
                self.finalize();
                Ok(())
            }
            Some(Err(e)) => Err(e),
            None => Err("capture worker did not report a result".into()),
        }
    }

    fn finalize(&mut self) {
        self.meta.status = "completed".into();
        self.meta.ended_at = Some(now_ms());
        self.meta.paused_ms = self.timeline.paused_total_ms();
        let _ = std::fs::write(
            self.dir.join("meta.json"),
            serde_json::to_vec(&self.meta).unwrap_or_default(),
        );
        // DONE marker: crash recovery treats a missing marker as "interrupted".
        let _ = std::fs::write(self.dir.join("DONE"), "");
    }

    pub fn summary(&self) -> SessionSummary {
        SessionSummary {
            session_id: self.id.clone(),
            duration_ms: self.timeline.position_ms(),
            session_dir: self.dir.to_string_lossy().into_owned(),
        }
    }

    /// Current state for the UI while the session is active.
    pub fn status(&self) -> SessionStatus {
        SessionStatus {
            id: self.id.clone(),
            dir: self.dir.to_string_lossy().into_owned(),
            started_at: self.meta.started_at,
            ended_at: self.meta.ended_at,
            status: self.meta.status.clone(),
        }
    }
}

// ---------------------------------------------------------------------------
// Chunked AES-256-GCM file format
// Repeated record:  u32 body_len (LE) | u64 offset_ms (LE) | 12-byte nonce |
//                   ciphertext (AES-GCM, includes 16-byte auth tag)
// A crash mid-record leaves a truncated tail: read_chunks stops at the
// first unreadable record, so earlier audio is never corrupted.
// ---------------------------------------------------------------------------

fn random_key() -> [u8; 32] {
    let a = uuid::Uuid::new_v4();
    let b = uuid::Uuid::new_v4();
    let mut key = [0u8; 32];
    key[..16].copy_from_slice(a.as_bytes());
    key[16..].copy_from_slice(b.as_bytes());
    key
}

fn now_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis() as u64)
        .unwrap_or(0)
}

fn append_chunk(
    f: &mut File,
    key: &[u8; 32],
    ctr: &mut u64,
    track_prefix: u32,
    offset_ms: u64,
    pcm: &[i16],
) -> std::io::Result<()> {
    *ctr += 1;
    let mut nonce = [0u8; 12];
    nonce[..4].copy_from_slice(&track_prefix.to_be_bytes());
    nonce[4..].copy_from_slice(&ctr.to_be_bytes());
    let cipher = Aes256Gcm::new_from_slice(key)
        .map_err(|e| std::io::Error::new(ErrorKind::InvalidInput, e.to_string()))?;
    let data =
        unsafe { std::slice::from_raw_parts(pcm.as_ptr() as *const u8, pcm.len() * 2) };
    let ct = cipher
        .encrypt(GenericArray::from_slice(&nonce), data)
        .map_err(|e| std::io::Error::new(ErrorKind::Other, e.to_string()))?;
    let mut body = Vec::with_capacity(12 + ct.len());
    body.extend_from_slice(&nonce);
    body.extend_from_slice(&ct);
    f.write_all(&(body.len() as u32).to_le_bytes())?;
    f.write_all(&offset_ms.to_le_bytes())?;
    f.write_all(&body)?;
    f.flush()
}

/// Read and decrypt all chunks. A truncated tail (crash) ends the read, not the data.
#[cfg(test)]
pub fn read_chunks(f: &mut File, key: &[u8; 32]) -> std::io::Result<Vec<(u64, Vec<i16>)>> {
    use std::io::Read;
    let cipher = Aes256Gcm::new_from_slice(key)
        .map_err(|e| std::io::Error::new(ErrorKind::InvalidInput, e.to_string()))?;
    let mut out = Vec::new();
    loop {
        let mut len = [0u8; 4];
        match f.read_exact(&mut len) {
            Ok(()) => {}
            Err(e) if e.kind() == ErrorKind::UnexpectedEof => break,
            Err(e) => return Err(e),
        }
        let body_len = u32::from_le_bytes(len) as usize;
        // A record truncated mid-way (crash) stops the read cleanly: earlier
        // chunks are intact, so UnexpectedEof anywhere in the record is EOF.
        let mut off = [0u8; 8];
        if f.read_exact(&mut off).is_err() {
            break;
        }
        let mut body = vec![0u8; body_len];
        if f.read_exact(&mut body).is_err() {
            break;
        }
        let nonce = &body[..12];
        let ct = &body[12..];
        let pt = cipher
            .decrypt(GenericArray::from_slice(nonce), ct)
            .map_err(|e| std::io::Error::new(ErrorKind::InvalidData, e.to_string()))?;
        let pcm: Vec<i16> = pt
            .chunks_exact(2)
            .map(|c| i16::from_le_bytes([c[0], c[1]]))
            .collect();
        out.push((u64::from_le_bytes(off), pcm));
    }
    Ok(out)
}

/// List all sessions on disk; a session without its DONE marker is "interrupted".
pub fn list_sessions(base: &Path) -> std::io::Result<Vec<SessionStatus>> {
    let mut out = Vec::new();
    let rd = std::fs::read_dir(base)?;
    for entry in rd {
        let p = entry.map_err(|e| e)?;
        if !p.path().is_dir() {
            continue;
        }
        let meta_path = p.path().join("meta.json");
        if !meta_path.exists() {
            continue;
        }
        let meta: Meta =
            match std::fs::read(&meta_path).ok().and_then(|b| serde_json::from_slice(&b).ok()) {
                Some(m) => m,
                None => continue,
            };
        let done = p.path().join("DONE").exists();
        out.push(SessionStatus {
            id: meta.id,
            dir: p.path().to_string_lossy().into_owned(),
            started_at: meta.started_at,
            ended_at: meta.ended_at,
            status: if done { "completed" } else { "interrupted" }.into(),
        });
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// Runnable checks (ponytail: non-trivial logic leaves a test behind)
// ---------------------------------------------------------------------------
#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn independent_nonces_and_stereo_timing() {
        let base = std::env::temp_dir().join(uuid::Uuid::new_v4().to_string());
        std::fs::create_dir(&base).unwrap();
        let paths = [base.join("sys.bin"), base.join("mic.bin")];
        let mut files = paths.each_ref().map(|p| File::create(p).unwrap());
        let mut frames = [0; 2];
        let mut counters = [0; 2];
        let setups = [TrackSetup { rate: 44100, channels: 2 }, TrackSetup { rate: 44100, channels: 1 }];
        for _ in 0..11 {
            flush_files(&mut files, &mut [vec![2; 882], vec![3; 441]], &mut counters,
                        &mut frames, &setups, &[7; 32]).unwrap();
        }
        drop(files);
        let bytes = paths.each_ref().map(|p| std::fs::read(p).unwrap());
        assert_ne!(&bytes[0][12..24], &bytes[1][12..24]);
        for path in paths {
            let chunks = read_chunks(&mut File::open(&path).unwrap(), &[7; 32]).unwrap();
            assert_eq!(chunks[10].0, 100);
            std::fs::remove_file(path).unwrap();
        }
        std::fs::remove_dir(base).unwrap();
    }

    #[test]
    fn python_decoder_fixture() {
        let path = std::env::temp_dir().join(uuid::Uuid::new_v4().to_string());
        append_chunk(&mut File::create(&path).unwrap(), &[7; 32], &mut 0, 1, 0, &[2, 3]).unwrap();
        let bytes = std::fs::read(&path).unwrap();
        std::fs::remove_file(path).unwrap();
        let hex: String = bytes.iter().map(|b| format!("{b:02x}")).collect();
        assert_eq!(hex, "200000000000000000000000000000010000000000000001531684abb0bafbb69a9285b9480309e2c0af65c8");
    }

    #[test]
    fn chunk_round_trip() {
        let key = [7u8; 32];
        let pcm: Vec<i16> = (0..5000).map(|i| (i % 255) as i16).collect();
        let path = std::env::temp_dir().join(format!("owlie_chunk_{}", uuid::Uuid::new_v4()));
        {
            let mut f = File::create(&path).unwrap();
            let mut ctr = 0u64;
            append_chunk(&mut f, &key, &mut ctr, 1, 0, &pcm[..1000]).unwrap();
            append_chunk(&mut f, &key, &mut ctr, 1, 1000, &pcm[1000..]).unwrap();
        }
        let mut f = File::open(&path).unwrap();
        let chunks = read_chunks(&mut f, &key).unwrap();
        assert_eq!(chunks.len(), 2);
        assert_eq!(chunks[0].0, 0);
        assert_eq!(&chunks[0].1, &pcm[..1000]);
        assert_eq!(chunks[1].0, 1000);
        assert_eq!(&chunks[1].1, &pcm[1000..]);
        let _ = std::fs::remove_file(&path);
    }

    #[test]
    fn chunk_tail_truncation_is_safe() {
        // Simulate a crash mid-record: write one full chunk + a partial record.
        let key = [9u8; 32];
        let path = std::env::temp_dir().join(format!("owlie_trunc_{}", uuid::Uuid::new_v4()));
        {
            let mut f = File::create(&path).unwrap();
            let mut ctr = 0u64;
            let pcm = vec![42i16; 200];
            append_chunk(&mut f, &key, &mut ctr, 1, 0, &pcm).unwrap();
            f.write_all(&[1u8, 2, 3, 4]).unwrap(); // garbage tail
        }
        let mut f = File::open(&path).unwrap();
        let chunks = read_chunks(&mut f, &key).unwrap(); // must stop, not panic
        assert_eq!(chunks.len(), 1);
        assert_eq!(chunks[0].1, vec![42i16; 200]);
        let _ = std::fs::remove_file(&path);
    }

    #[test]
    fn timeline_excludes_paused_time() {
        let t = Timeline::new();
        std::thread::sleep(Duration::from_millis(60));
        let before = t.position_ms();
        t.pause();
        std::thread::sleep(Duration::from_millis(80));
        assert_eq!(
            t.position_ms(),
            before,
            "position must be frozen while paused"
        );
        t.resume();
        assert!(t.paused_total_ms() >= 80);
        std::thread::sleep(Duration::from_millis(40));
        assert!(
            t.position_ms() > before,
            "position must advance after resume"
        );
    }

    #[test]
    fn crash_recovery_marks_interrupted() {
        let base =
            std::env::temp_dir().join(format!("owlie_recover_{}", uuid::Uuid::new_v4()));
        let dir = base.join("s1");
        std::fs::create_dir_all(&dir).unwrap();
        let meta = Meta {
            id: "s1".into(),
            started_at: 0,
            ended_at: None,
            status: "recording".into(),
            paused_ms: 0,
            sys_is_loopback: true,
            sys: TrackMeta {
                sample_rate: 48000,
                channels: 1,
                format: "pcm16le".into(),
            },
            mic: TrackMeta {
                sample_rate: 48000,
                channels: 1,
                format: "pcm16le".into(),
            },
        };
        std::fs::write(
            dir.join("meta.json"),
            serde_json::to_vec(&meta).unwrap(),
        )
        .unwrap();

        let listed = list_sessions(&base).unwrap();
        assert_eq!(listed.len(), 1);
        assert_eq!(listed[0].status, "interrupted");

        std::fs::write(dir.join("DONE"), "").unwrap();
        assert_eq!(list_sessions(&base).unwrap()[0].status, "completed");
        let _ = std::fs::remove_dir_all(&base);
    }
}
