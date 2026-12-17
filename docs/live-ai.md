# Live AI · Windows development preview

## Use it

1. Start Docker Desktop (Linux containers), the normal API and the Tauri desktop. Keep the existing Compose services for post-meeting processing. See [worker operations](phase3.md).
2. Sign in. Choose **Live AI** in the sidebar and check **Use local AI for future recordings**. This preference is off by default and persists on this PC. Changing it applies to the next recording.
3. With everyone's permission, press **Start recording with live AI** or Start on the bar. Confirm the live AI reminder. The dashboard selects Live AI. Use the arrow on the floating bar to reopen it if hidden.
4. After startup, follow draft captions, summary excerpts, possible decisions and actions. Ask a question for time-stamped matching excerpts. Use the bar to pause, resume or stop. Previously queued text can finish appearing during a pause. No new paused audio should enter the queue.
5. Stop discards live notes and any unprocessed preview blocks. Normal encrypted upload and separate post-meeting processing continue. The final transcript can differ. No live answers, speaker vectors or preview notes are written to Supabase by this feature.

## Local installation

The reviewed laptop already has the image and model cache. On another development PC use the existing [Phase 3 setup](phase3.md) first, including authorized Community-1 access. The existing worker image must be tagged `owlie-worker:latest` and the Docker Desktop context must be `desktop-linux`. The default Compose project creates the `owlie_models` volume. From Back-end in PowerShell, after the existing worker has cached Community-1, run the following to prepare the two extra public models and live image.

```powershell
docker --context desktop-linux run --rm -v owlie_models:/models -e HF_HUB_DISABLE_XET=1 owlie-worker:latest python -c "from faster_whisper.utils import download_model; from huggingface_hub import hf_hub_download; download_model('tiny',cache_dir='/models'); [hf_hub_download('sentence-transformers/all-MiniLM-L6-v2',p,cache_dir='/models') for p in ('tokenizer.json','onnx/model_quint8_avx2.onnx')]"
docker --context desktop-linux build --pull=false -t owlie-live:local -f Dockerfile.live .
powershell.exe -NoProfile -File tools/evaluate-speech.ps1 -Live
```

Rebuild the live image after changing live.py or the underlying worker dependencies. The image uses the existing CPU worker stack including NumPy, SciPy, torch, tokenizers and ONNX Runtime. The synthetic test uses Windows David and Zira voices. It streams generated blocks to the container without a capture device, database or network. It checks A-B-A-B, microphone labeling, summary and action references, a question with a known Monday answer and an unrelated question. It does not measure live desktop latency. From Front-end/src-tauri the additional native Docker test is `cargo test --lib offline_inference_protocol -- --ignored`.

## Two-minute speech replay

From `Front-end/src-tauri`, after building the current live image, run this separately from the quick model check. The development PC needs the same Windows voices, Docker Desktop and model cache. No live login, physical input devices or Supabase writes are involved.

```powershell
cargo test --lib paced_live_replay -- --ignored --nocapture
```

The test generates four English sentences with David and Zira, then repeats them across twenty six-second slots. The simulated microphone speaks simultaneously in five slots. The test delivers both PCM tracks to the actual Rust preview queue at 100 ms intervals. The local Docker process loads the models, transcribes, labels and answers a launch-date question. The test allows queued rows to finish after the 120-second input ends, so compare rows at Stop with total rows. The actual app discards unfinished previews on Stop.

The report separates model startup, first caption, and median and 95th-percentile delay from the predicted segment start and end. Timings include queueing and inference, sampled at the native output, before the dashboard's one-second poll. Word errors are token edits against known text per track. Each remote caption votes for the slot it overlaps most. The longest overlap in each slot determines its provisional label. This checks consistency for an alternating two-voice pattern, not general diarization error. The replay fails on model, transport, missing-track or question failure and dropped blocks. Latency, word errors and speaker agreement are reported without inventing quality thresholds.

## Desktop verification still required

1. With an authorized test account, cancel the reminder from the dashboard and from the bar. Neither path should create a recording or start live inference. Explicitly start a synthetic session and confirm the bar stays visible when closing the dashboard.
2. Use isolated synthetic playback and microphone signals. Confirm separate sources, pause and resume, no paused speech in subsequent results, and continuous timestamps across silent playback. Ask a supported and an unrelated question. Reopen via tray and verify the current session.
3. Check that sign-out or changing accounts is blocked while active. Stop and ensure the next session begins without the previous captions or questions. With Docker unavailable, confirm the preview reports failure while local recording and Stop remain usable.
4. On an explicitly authorized test backend verify live transfer recovery and the owner-visible final transcript. The automated Rust test `cargo test --lib upload::replay` uses only a loopback mock. It interrupts a multipart transfer, reloads persisted state, checks that completed parts are skipped, and requires server size confirmation. It cannot prove remote object storage or processing.

## Design and limits

- The explicit Start command creates at most one live assistant for the session. Rust runs Docker with no network, no logging driver, no pull, a read-only model volume, no account secrets and private stdin/stdout. Local Docker and image provenance are trusted. Never redirect the context to a remote engine. The application is currently a developer build that requires Docker Desktop.
- session.rs sends a copy of per-track PCM into live.rs after encrypted chunk writes. Windows automatic capture uses the default playback endpoint with WASAPI loopback. Missing playback callbacks are padded against cumulative microphone frames. The queue permits 12 blocks. Blocks entirely below the worker's silence threshold bypass the queue without shortening the recording timeline. A slow assistant drops preview blocks with a visible counter instead of blocking recording. Normal blocks end at a quiet boundary after three seconds or at roughly six seconds. Pause flushes short tails. Long continuous speech can be split mid-word.
- app/workers/live.py runs independent CPU Whisper Tiny INT8 inference, VAD and greedy decoding per block. Microphone is labeled by source. The Community-1 embedding model clusters remote segments by cosine similarity for this session only. Short or overlapping speech, echoes and a changed input device can produce incorrect labels. No verified human identity is inferred.
- Quantized MiniLM ranks representative transcript excerpts from the last 60 segments and retrieves up to three relevant quotes across the current session. The most recent 80 captions appear in the panel. Decisions and tasks use English cue phrases. These are suggestions, without durable assignments or generative reasoning. English is the only evaluated language. No paid API, public streaming endpoint, schema change or raw live audio upload is required.
- The main window polls the native session every second while on this page. It retrieves only the current local account's preview. Sign-out is blocked during capture. Stop releases the preview, and returning to a new session resets the history. Missing optional models disable their own features. Check the image and cache if the assistant is unavailable. Live inference failures must leave encrypted recording and Stop usable.
- Acceptance still requires a Windows session with isolated synthetic signals, signed-in dashboard, both start paths, consent cancellation, pause, resume, Stop, close/reopen, account boundaries, missing Docker, load/backpressure, upload recovery and final transcript verification. Do not record real participants for QA. The separate Phase 3 five-minute benchmark remains open.
