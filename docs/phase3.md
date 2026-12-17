# Phase 3 worker operations

## Run locally

Use Docker Desktop in Linux mode. Start the existing FastAPI service separately. From Back-end, use PowerShell.

```powershell
docker compose up -d --build
docker compose ps
docker compose exec -T redis redis-cli ping
docker compose exec -T worker celery -A app.workers.celery_app:app inspect ping
```

The Compose project is owlie. Redis has no published port. Celery runs one embedded beat scheduler and one inference slot by default. Keep one worker container with this configuration. To scale horizontally, move beat to a single separate service first. Do not run a second scheduler on the same queue.

Use the existing private database, recording bucket, S3 credentials and wrapping key from the ignored backend environment file. The worker does not need a Supabase service role key. Never print the expanded Compose configuration. Worker inference packages and FFmpeg are installed in the worker image. CPU INT8 and multilingual small are the defaults. GPU deployment would need a CUDA-compatible image, runtime and device configuration.

The public Whisper model is downloaded to the persistent models volume on first use. For real speaker labeling, accept the [Community-1 access conditions](https://huggingface.co/pyannote/speaker-diarization-community-1) and provide a read token in HF_TOKEN. Recreate the worker after changing its environment. A local model directory can also be supplied through DIARIZATION_MODEL with the appropriate model files mounted. Never commit credentials or share audio in logs.

## Processing contract

New uploads create a database job only after all registered tracks have verified sizes. A periodic dispatch sweep publishes committed IDs every 15 seconds when the worker is available. A queued job without a successful claim becomes eligible for dispatch again after 60 seconds. Check worker health and Redis if a job remains queued.

Running workers renew a three-minute lease every 30 seconds. Late results from a stale claim cannot overwrite current results. Transient transport failures use 30, 120 and 600 second delays before the fourth and final attempt. Database timestamps are UTC. Temporary audio is stored in individual private worker directories and cleaned up on normal exits and handled errors. After an unclean container exit, recreate the worker to clear its writable layer. Keep the model volume.

The default maximum input is 2 GiB per track and four hours of reconstructed audio. FFmpeg has a 600-second timeout. System and microphone tracks use per-track prefixes and cumulative PCM frames. Prefix zero identifies legacy chunks. Decode their continuous PCM stream without using the old rounded offsets for placement. New nonce separation does not retroactively repair encryption of previously captured audio.

## API for review

All routes below require a user bearer token and an active meeting owned by that user. The prefix is `/api/v1/meetings/{meeting_id}`.

| Method and suffix | Behavior |
| --- | --- |
| GET /processing | Job status, stage, progress, attempts, error code and language. Progress is a stage estimate. |
| GET /transcript | Ordered segments and next_after. Send the prior next_after as after. Default 100, maximum 500. |
| GET /speakers | Speaker IDs, anonymous speaker keys and optional display names. |
| POST /retry | Returns 202 for failed or partial jobs. Other states return 409. |

A partial job leaves the meeting Completed with timestamped words and no speaker assignment. Retry processes the audio again for diarization and reuses the saved words. Results are replaced atomically. Deleted meetings reject requests and cancel queued or active jobs. Previously completed uploads are not automatically backfilled.

## Checks

After the initial Community-1 download, verify the persistent cache from Back-end with the network disabled for Hugging Face Hub. Expect `SpeakerDiarization`.

```powershell
docker compose exec -T -e HF_HUB_OFFLINE=1 worker python -c "from app.workers.speech import speaker_model; print(type(speaker_model()).__name__)"
```

Check the processing job itself for `completed`, progress 100 and no error. A meeting marked Completed can still have a partial job. Check speaker references on the saved transcript segments.

Use synthetic speech only. Run the offline Python suite with `python -m pytest --ignore=tests/test_supabase.py`. Set OWLIE_TEST_POSTGRES=1 and run the full suite to include transaction-scoped PostgreSQL tests and the live connectivity probe. For Rust, run `cargo test --lib` in Front-end/src-tauri. See the task tracker for outstanding hardware and model checks.

## Reproduce the synthetic evaluation

From Back-end, use Windows PowerShell with Microsoft David Desktop and Microsoft Zira Desktop installed. Start the worker and cache both models first. Run each check separately while the worker is idle.

```powershell
powershell.exe -NoProfile -File tools/evaluate-speech.ps1
powershell.exe -NoProfile -File tools/evaluate-speech.ps1 -Long
```

The short check synthesizes four English turns in A-B-A-B order and streams them into a separate process in the worker container. No meeting, storage object or database job is created. The process uses cached models, four OpenMP threads and FFmpeg normalization to 16 kHz mono. The clips have no overlapping speakers.

- WER is the minimum word edits divided by reference words. The tokenizer lowercases English words and removes punctuation.
- DER uses pyannote.metrics over the entire recording with zero boundary tolerance. The clip score includes the synthesizer's pauses. The second estimate labels activity independently using 20 ms frames above -50 dBFS RMS, bridging gaps shorter than 250 ms. Both use the known synthetic speaker for each clip. Neither reference is a human annotation.
- For each turn, the longest overlapping aligned transcript segment must match the expected speaker after global label mapping. The check requires two distinct model labels.
- The long check repeats and trims the synthetic audio to exactly 30 minutes. Timing includes model initialization, transcription, diarization and alignment. It excludes synthesis, normalization, upload, queueing and persistence. A timeout fails the performance check. Native operations may return control to Python after the 300-second cutoff. Passing this check would still require a complete upload-to-result benchmark.
