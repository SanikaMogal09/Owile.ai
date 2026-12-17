# Changelog

## 2026-12-18 · Phase 3B verification

- Added a two-minute Windows synthetic replay feeding the Rust queue and Docker models at real-time speed. Added live caption end timestamps. The first scorer used start times alone and reported 10/20. Inspection showed a caption starting at 5.76 s belonged primarily to the next six-second slot. Corrected the evaluator to use greatest overlap. This is a scoring correction, not a speaker model improvement.
- Repeat run reported model readiness at 10.9 s and first caption at 12.4 s. Start-to-caption median 6.11 s, p95 9.36 s. End-to-caption median 2.75 s, p95 6.311 s. All 39 rows arrived by Stop. Zero queue drops. Expected remote speaker matched 20/20 turns. Token edit counts were 10/255 remote and 0/60 microphone. The fixed script repeats four English lines. These are native results before UI polling. Other build activity overlapped this run. Do not treat them as a production benchmark.
- Skip inaudible preview packets before enqueueing without changing the stored tracks. Guard account changes while capturing. Added tests for session and account isolation, missing models and incremental updates.
- Tested the native multipart path against an isolated local HTTP stub returning 503 on microphone part two. Reloaded IDs and ETags and completed only the missing part. Resume state now uses temporary-file replacement, reports read/write failures, rejects missing ETags and verifies reported sizes for resumed and newly completed tracks. No remote writes.
- Cargo check, build and 19 Rust tests passed plus the separate paced replay. The initial test rebuild hit a Windows linker lock while the first replay ran. Sequential retry passed. Frontend build passed. Offline Python suite passed 39 with two database skips and two warnings. The short live smoke test passed. Computer Use denied launching srcowlieapp. Interactive and Windows hardware checks, live storage verification and broader speech evaluation remain open.

## 2026-12-18 · Live AI development preview

- Added an opt-in Live AI desktop page, explicit recording reminder, local bounded audio feed, account-scoped polling, private per-session Docker inference and separate post-session processing. See [setup and constraints](live-ai.md).
- Cached multilingual Whisper Tiny and quantized MiniLM alongside existing Community-1 weights. Built owlie-live:local. Live captions use source and provisional voice labels. Summary and answers are transcript excerpts. English decision/action cues are provisional.
- Updated automatic Windows capture to use render loopback, support floating-point samples and fill playback silence. Fixed reversed native multipart ETag selection. Blocked logout during capture.
- Synthetic live check passed A-B-A-B, microphone, highlights, an action, a relevant question and an unrelated question. One run took 22.69 seconds including 13.70 seconds of startup for five supplied blocks. This is a batch of synthetic inputs, not end-to-end latency. Initial checks exposed padded MiniLM tokens and unstable short speaker segments. Disabled tokenizer padding and added adjacent context for brief voice samples.
- Frontend build, cargo check and native build passed. All 15 Rust tests passed including the opt-in Docker protocol test. Offline pytest passed 39 with two database tests skipped and two warnings. Windows Computer Use denied launching the app. Physical device capture, window interaction, desktop upload and long-meeting latency remain unverified.

## 2026-12-07
- Project pivoted from PCare (diagnostic centre app) to Owlie.ai (AI Meeting Desktop Companion).
- All project documentation updated: PRD.md, architecture.md, database.md, uiux.md, decisions.md.
- Source materials: Owlie.ai System Design Document, App Workflow diagram, System Architecture diagram, Desktop Companion UI mockup.
- Dev toolchain installed: .NET 8 SDK 8.0.403, Python 3.13.1, Node.js v25.9.0, Rust 1.100.1, Tauri CLI.
- Solution scaffolded: `Owlie.sln` with `Owlie.Core` (net8.0), `Owlie.Core.Tests` (xunit, 1 passing test), `Owlie.Service` (FastAPI, pyproject.toml), `Owlie.App` (Tauri React/TS scaffold).

## 2026-12-08
- Supabase project connected (`gpimaoxrpqqwhjkeifsv`); credentials stored in `Back-end/.env` (gitignored).
- Google OAuth credentials added to `.env` / `.env.example` (Google Calendar + Supabase Google provider).
- Repo restructured: FastAPI backend in `Back-end/`, Tauri app in `Front-end/`; `Owlie.sln` paths updated.
- SaaS auth: Supabase email/password + Google OAuth; backend JWT validation via JWKS (`app/core/auth.py`); auth router (`/auth/register`, `/auth/login`, `/auth/oauth/google`).
- Database: SQLAlchemy 9-table model (`app/core/models.py`), Alembic setup (`alembic.ini`, `migrations/env.py`, `versions/0001_initial_schema.py`), async engine (asyncpg).
- Docs updated: CLAUDE.md (layout + auth), database.md (Alembic), decisions.md (3 new entries).

## 2026-12-08 (Phase 1 — desktop capture foundation, first slice)
- Tauri two-window setup: `main` (app shell) + `toggle-bar` (floating, transparent, always-on-top, undecorated, skip-taskbar, docked bottom-center via `dock_toggle_bar`).
- System tray icon: left-click toggles the bar, menu opens main / quits; closing the toggle bar hides it (app stays in tray).
- Toggle bar UI built to the "Owlie.ai — Desktop Companion UI" design: exact palette (cream/sage `#4b6e51`/`#eaeee4`), Owlie owl mascot with the design's fly-in/perch/blink animation loop (14s, wings .16s), hover hop, `prefers-reduced-motion` respected.
- Consent-first state machine in `ToggleBar.tsx` (idle→capturing→paused→stop) with a real-timestamp timer (drift-free, pause-aware) and a pulsing red recording dot. No dummy data.
- Verified: `npm run build` (tsc + vite) and `cargo build` both pass. Next: WASAPI capture + session manager.

## 2026-12-08 (Phase 1 complete — Rust capture layer + session manager)
- Rust capture layer (`src-tauri/src/session.rs`, cpal 0.15.3): dual-track WASAPI capture — system loopback (auto-detected, name-based "Loopback"/"Stereo Mix") + default mic, I16 PCM. Device enumeration via `list_input_devices`.
- Session manager: `Session` with start/pause/resume/stop. Because `cpal::Stream` is not `Send` (WASAPI handles are thread-bound), a worker thread owns the streams and the file writer; `Session` holds only `Send` control handles (`ctrl`/`done` channels).
- Encrypted local buffering: chunked AES-256-GCM (`Aes256Gcm`, generic-array nonce) written to per-track `sys.bin`/`mic.bin`; 32-byte per-session key. Pause-aware `Timeline` (wall-clock minus paused time); chunk offsets derived from exact sample counts (no wall-clock duplication).
- Crash recovery: a session dir without its `DONE` marker is reported "interrupted" by `list_sessions`; a truncated final record stops the read cleanly (earlier chunks intact).
- Tauri commands wired in `lib.rs` (`start_capture`, `pause_capture`, `resume_capture`, `stop_capture`, `capture_status`, `list_input_devices`, `list_sessions`); `ToggleBar.tsx` now invokes the real capture commands (start/pause/resume/stop) with a busy guard + inline error hint (no dummy state).
- Verified: `cargo test --lib` (4/4 session tests: chunk round-trip, tail truncation safety, paused-time exclusion, crash recovery), `cargo build`, and frontend `tsc --noEmit` all pass. Phase 1 closed.

## 2026-12-09 (Phase 2 — session/meeting APIs + resumable upload)
- Meetings router (`app/routers/meetings.py`): `POST /meetings` registers a capture session as a meeting + one recording row per track, keys wrapped with the server KMS key (`app/core/keywrap.py`); `GET /meetings` owner-scoped list; `GET /meetings/{id}` with 403 on foreign owner.
- Recordings router (`app/routers/recordings.py`): S3 multipart upload coordination — `upload-plan` returns presigned part-PUT URLs (idempotent: re-call with an existing uploadId resumes from completed parts), `complete` finalizes, verifies size via HEAD, writes an audit event.
- SigV4 presigning implemented in stdlib (`app/core/storage.py`, ~80 lines hmac/hashlib) — no boto3. Supabase S3 endpoint, service-role credentials server-side only; the client never sees AWS keys, only short-lived presigned URLs.
- Client upload pipeline (`Front-end/src-tauri/src/upload.rs`): register → per-track plan → PUT parts (8 MiB, 3 retries w/ backoff) → complete. Resume-safe: state in `upload_state.json` per session dir; a restart continues from the last completed part. `login`/`logout`/`auth_status` commands persist the Supabase JWT at `auth.json`.
- Verified: backend pytest (14/14 incl. key custody, presign structure, upload plan/complete, size-mismatch + foreign-owner rejections), .NET build + test, `cargo check` + `cargo test` clean (4/4).

## 2026-12-09
- Phase 2 verification pass: marked "Session/meeting APIs, upload coordination" and "Resumable upload" done in `plans/task.md` after re-running all three test suites (14 pytest / 1 dotnet / 4 cargo).
- Rust hygiene: `read_chunks` gated `#[cfg(test)]` (used only by in-file tests), `Read` import moved inside it — `cargo check` now zero warnings.

## 2026-12-17
- Verified the Google provider is enabled and the project region is Tokyo. Database, storage and end-to-end checks remain open.
- Updated settings to ignore unrelated CLI variables and hide validation inputs. Corrected S3 signing and multipart XML handling. Added regression checks for credential isolation and multipart requests.
- Verified 18 offline Python tests, Python compilation, .NET build and one .NET test.

## 2026-12-17 ? Supabase verification
- Verified API recovery, schema, private storage round trip and unauthorized access denial. Applied the existing 0002 SQL to the empty recordings table. No policy or persistent grant changes.
- Updated JWT validation for ES256, issuer and audience. Fixed async session cleanup and timezone handling. Database routes report 503 for an unconfigured connection while authentication stays available.
- Updated recording paths and desktop track selection. Verified 19 Python tests, four Rust tests, .NET build and one .NET test.
- Authenticated REST returned 403. All 14 isolated SQL checks passed with rolled-back grants. FastAPI login passed, live meeting CRUD and signed multipart delivery remain unverified.

## 2026-12-17 ? Live backend retest
- Started FastAPI with the updated settings. PostgreSQL CRUD passed in a rolled-back transaction. Two-user API checks confirmed meeting creation, read, list and cross-user denial. PATCH and DELETE returned 405.
- Authenticated REST reads of profiles, workspaces and meetings returned 403 (42501). The authenticated role lacks table grants.
- Direct private Storage and signed S3 round trips returned matching bytes. Backend multipart uploads had null owner_id, so the owner's JWT could not download those objects through Storage. Removed synthetic fixtures and left permissions unchanged.

## 2026-12-17 ? Integration fixes and final retest
All 13 live checks passed against the restarted backend using two disposable users. No additional grants or changes to bucket permissions were required.

| Check | Result |
| --- | --- |
| Backend startup | PASS 200 |
| PostgreSQL connectivity | PASS 9 tables with RLS |
| Database CRUD | PASS rolled back |
| Authentication | PASS two logins |
| Authenticated REST/RLS | PASS nine reads, profile isolation, workspace visibility before and after membership |
| Meeting creation | PASS 201 |
| Retrieval and listing | PASS owner 200 |
| Update and soft deletion | PASS PATCH 200, DELETE 204, retained row hidden from API and REST |
| Cross-user isolation | PASS foreign read, edit, delete, upload plan and download authorization denied |
| Private Storage | PASS direct upload and matching download, anonymous and foreign reads denied |
| Multipart S3 | PASS signed PUT and verified completion |
| Signed S3 download | PASS matching bytes |
| Backend-authorized download | PASS matching bytes with null storage owner_id, anonymous 401, foreign 403, deleted 404 |

Applied migration 0003. Verified edit, deletion and download audit events. Cleaned up disposable fixtures. Full Python suite passed 22 tests with four warnings. To include the PostgreSQL integration test, set OWLIE_TEST_POSTGRES=1 for the pytest process in Back-end. It uses temporary identities inside a rolled-back transaction.

## 2026-12-17 ? Phase 3 pipeline
- Corrected nonce separation, multichannel frame timing and completed-track resume. Added Rust/Python compatibility fixture.
- Applied migration 0004. Added durable jobs, private Redis, Celery, authenticated media decoding, FFmpeg mix, faster-whisper, optional pyannote labeling and owner-only review APIs.
- Live two-track test used synthetic English speech at 22,050 Hz and a silent second track. Duplicate completions produced one job. Whisper returned 19 timestamped words and four selected keyword matches. Missing HF_TOKEN caused a partial result. Retry preserved the transcript. A second user received 403 on all four routes. Soft deletion returned 204 and subsequent transcript access returned 404. Disposable objects, rows and users were removed.
- Redis restart passed with worker reconnection and resumed dispatch. PostgreSQL tests covered duplicate claims, lost publication, lease recovery, stale result rejection and speaker persistence. All 35 Python tests passed with four warnings, all six Rust tests passed, the TypeScript production build passed, and the .NET build and single test passed.
- Performance target missed. On this machine, the multilingual small CPU INT8 transcription benchmark reached an audio timestamp of 115 seconds at 322 seconds elapsed on 30 minutes of repeated synthetic speech. Stopped after the five-minute budget at a segment boundary. Peak process RSS was about 2.26 GiB. This is a partial ASR benchmark with no diarization. Full WER, DER and GPU performance remain unverified.
- Forced worker interruption during synthetic speech inference. Recreated the worker and expired only the test lease early. Attempt two recovered the partial transcript with 19 rows and 19 distinct sequence numbers. Both test users, recording objects and meeting fixture were cleaned up.

## 2026-12-17
- Rebuilt the desktop views using the supplied HTML's local fonts, icons and visual styles. Added a labeled signed-out preview and authenticated meeting, speaker and transcript reads. Calendar sync, playback, generated summaries, extracted tasks and Q&A remain pending.
- Changed the main window to hide on Close. The floating bar and tray restore the existing window, including when minimized or mostly off screen. Quit still exits. Kept the owl animation clear of recording controls.
- The production frontend build passed. Phase 3 speaker identification, accuracy and performance work remains open.
- Added Continue with Google, system-browser PKCE sign-in, cancellation, timeout and native session reuse. Fixed the API exchange to receive JSON and return only the Supabase email and access token to Rust. Both sign-in methods and session status now expose only the email to React.
- Desktop production build passed. Nine Rust tests passed including a synthetic loopback callback. Python suite excluding the live Supabase test passed 37 with two skips. Live Google provider enabled and authorization redirected to accounts.google.com. Allowlist change and interactive consent remain pending.
- Local development uses port 8001 via app-data settings.json because the old API was still bound to 8000. The source default remains 8000.
- Added the approved desktop callback `http://127.0.0.1:43821/auth/callback` to Supabase Auth. Readback confirmed the site URL stayed unchanged and Google remained enabled. The live PKCE request redirected to Google (302) and reached the sign-in page (200). Account consent and desktop session completion remain untested.
- Recreated the worker and downloaded Community-1. Resolved the PyTorch checkpoint loading error with three scoped pyannote task types. Verified offline cache load after recreation, Redis PONG and Celery ping.
- Ran the Celery task directly inside the worker using four synthetic David/Zira turns, local encrypted bytes in place of object download and disposable PostgreSQL 17. Real decryption, FFmpeg, Whisper small, Community-1, alignment and persistence completed in 102.9 seconds for 23.55 seconds of audio. Job completed on attempt one at 100% with no error. Two distinct speakers covered all four transcript segments in A-B-A-B order. Python suite passed 37 with two skips. Supabase data and settings were unchanged.
- Phase 2 Google check confirmed a recent Supabase Google session. The local session was absent at verification, so the signed-in meeting list and sign-out remain open. Backend authentication and Phase 2 tests passed 24 checks, and all three native OAuth tests passed.
- User confirmed intentionally signing out of Owlie after Google login. Verified the local session was cleared. Google-authenticated meeting list display still needs confirmation.
- Phase 2 complete. The user confirmed Google login returned to the dashboard and the meetings area loaded without an error before intentional sign-out.
- Added reproducible offline Phase 3 evaluation scripts and two tests of the synthetic reference timing. Python suite excluding the live connectivity probe passed 39 tests with two skips. No database or storage changes.
- The 23.553-second alternating two-voice fixture had 4/4 correctly attributed turns, zero speaker confusion and zero edits across 51 words. Full-clip DER was 25.77% with 5.5549 seconds of missed detection. Excluding long silences using an independent energy threshold yielded estimated DER of 4.08% with 0.6234 seconds of false alarm and 0.0044 seconds missed. The second run took 62.04 seconds and emitted a pyannote pooling warning. This clean synthetic fixture does not establish real-world accuracy.
- The 30-minute repeat on the i5-1335U Docker CPU worker exceeded the 300-second limit during Whisper small INT8 transcription. The cutoff returned at 301.9 seconds. Diarization and persistence were never reached. Phase 3 performance remains open.
- Closing the idle workspace now hides both native windows and cancels pending Google sign-in. Tray Open restores both windows. Capture and pause keep the controls available. Native build and all 11 Rust tests passed. The app was left closed, with live tray interaction pending.
