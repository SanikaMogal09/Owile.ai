# Tasks

Status: `[ ]` todo · `[~]` in progress · `[x]` done (verified by build + tests)

## Phase 0: Foundation
- [x] Architecture from uploaded design documents (`docs/architecture.md`)
- [x] Project docs updated: CLAUDE.md, PRD, decisions, uiux, database
- [x] Ponytail working style (`docs/ponytail.md`)
- [x] `git init`, .gitignore (VisualStudio), solution `Owlie.sln` with `Owlie.App`, `Owlie.Core`, `Owlie.Service`, `Owlie.Core.Tests`
- [x] Install .NET 8 SDK, Python 3.11+, Tauri/Node toolchain on the dev machine

## Phase 1: Desktop capture foundation
- [x] Tauri shell: tray icon, floating toggle bar, main window
- [x] Rust native layer: WASAPI loopback capture, microphone capture, audio device enumeration (`src-tauri/src/sessionrs`,cpal 0.15)
- [x] Session manager: start/pause/resume/stop, timestamps, AES-256-GCM encrypted local buffering, crash recovery (`Session` + worker thread, 4 unit tests)
- [x] React UI: toggle bar states (idle/detecting/capturing/paused/uploading/error), elapsed timer, recording indicator, wired to real capture commands (`ToggleBar.tsx`)

## Phase 2: Backend foundation
- [x] FastAPI project: auth validation (Supabase JWT via JWKS, `app/core/auth.py`), auth router (register/login/Google OAuth)
- [x] Supabase setup: connection verified, SQLAlchemy models (9 tables, `app/core/models.py`), Alembic migrations (`migrations/versions/0001_initial_schema.py`), RLS policies (`migrations/001_initial_schema.sql` — apply in Supabase dashboard)
- [x] Verify Google provider is enabled in Supabase.
- [x] Check desktop PKCE challenge, callback parsing, synthetic loopback response and mocked Supabase exchange. Production UI build passed. Live Supabase authorization returned HTTP 302 to Google.
- [x] Add and verify the exact Supabase redirect `http://127.0.0.1:43821/auth/callback`. Confirm the live OAuth request reaches Google's sign-in page.
- [x] Verify interactive Google authentication in Supabase. A new Google session was confirmed on 2026-12-17.
- [x] Confirm desktop sign-out after interactive Google login. User confirmed signing out and the local session was absent.
- [x] Confirm the Google-authenticated dashboard loaded the meetings area without an error. User confirmed the live desktop result before sign-out.
- [x] Use dedicated S3 credentials for signing and reject privileged API keys as access IDs (offline tests)
- [x] Verify nine tables, RLS flags, 13 public policies, two storage policies, private bucket and upload migration 0002. HTTP 544 cleared.
- [x] Verify private upload, byte-for-byte download, owner-scoped filenames and denial of unauthorized reads and writes with disposable users.
- [x] Verify owner/member access and cross-user isolation under the authenticated role with temporary grants in a rolled-back SQL test.
- [x] Verify authenticated REST access on all nine tables, profile updates, workspace membership and cross-user isolation. No additional grants required.
- [x] Verify PostgreSQL connectivity and transactional meeting CRUD (rolled back).
- [x] Verify FastAPI sign-in, meeting creation, retrieval, listing and cross-user denial against live PostgreSQL.
- [x] Verify owner-only title PATCH (200) and soft DELETE (204), audit events, foreign-user denial (403) and hidden deleted rows (404).
- [x] Verify live multipart upload, size verification and signed S3 download with dedicated credentials.
- [x] Verify backend-authorized signed GET on S3 uploads with null storage owner_id. Matched bytes, 300-second expiry, foreign 403, anonymous 401 and deleted 404.
- [x] Session/meeting APIs, upload coordination
- [x] Resumable upload: signed URL flow, retry logic, verification on client

2026-12-17 verification: 13/13 live checks passed and 22/22 Python tests passed, including the PostgreSQL rollback test. See [changelog](../docs/changelog.md).

## Phase 3: AI worker pipeline

See [worker operations](../docs/phase3.md) for setup, API contracts and live test requirements.

### Capture and processing infrastructure
- [x] Separate AES-GCM nonces by track and calculate timestamps from cumulative sample frames. Rust and Python share an encrypted fixture.
- [x] Preserve legacy decoding, detect corrupt chunks, verify checksums and avoid restarting completed tracks.
- [x] Set up Docker CPU worker, private Redis, FFmpeg, persistent model cache and health checks.
- [x] Apply migration 0004 for durable meeting jobs, ownership-based reads and unique sequence numbers.
- [x] Wait for all registered tracks. Verify idempotent completion with duplicate requests against both tracks.
- [x] Test transient retry, missing queue publication, expired leases and stale worker rejection in automated tests.
- [x] Redis restart with no active jobs. Worker reconnected and resumed dispatch.
- [x] Force worker termination during live synthetic transcription. Recreated worker reclaimed the job after accelerated test lease expiry and published 19 distinct segments on attempt two.

### Speech and persistence
- [x] Stream private downloads, authenticate chunks and normalize the two tracks to a 16 kHz mono mix.
- [x] Run faster-whisper small on CPU. The live synthetic English fixture produced 19 timestamped words and matched four selected keywords.
- [x] Run pyannote.audio Community-1 on labeled two-speaker synthetic audio. Cached offline load passed. The isolated worker task completed on attempt one with four labeled transcript segments in A-B-A-B order.
- [x] Align by temporal overlap with tested ties, speaker transitions, gaps and silence.
- [x] Save transcript and processing state. Verify labeled speaker persistence and display-name preservation with a PostgreSQL rollback test.
- [x] Keep partial transcripts readable and verify speaker-only retry preserves words when the model is unavailable.
- [x] Verify processing, transcript, speakers and retry authorization. A second live account received 403 on all four routes.
- [x] Verify owner transcript retrieval, soft-delete protection and synthetic fixture cleanup.
- [x] Run real-model attribution, WER and DER on labeled synthetic speech. Two speakers, 4/4 turns, 0/51 word errors, 25.77% full-clip DER and 4.08% estimated speech-activity DER. Results cover this fixture only.
- [ ] Meet the five-minute target for a 30-minute meeting with both inference stages enabled. The repeat CPU INT8 benchmark timed out at 301.9 seconds in Whisper small, before diarization. See [benchmark instructions](../docs/phase3.md#reproduce-the-synthetic-evaluation).

## Phase 3B: Optional live AI alongside the post-session pipeline

See [Live AI](../docs/live-ai.md). This expands the original MVP by user request. It does not close the Phase 3 five-minute post-upload requirement.

- [x] Verify isolated Docker inference with synthetic A-B-A-B remote voices, microphone label, highlight and action references, cited launch-date retrieval and unrelated-question abstention. Native protocol test and builds passed.
- [x] Test native live snapshot account isolation, stale session questions, incremental results, pause status, absent notes and failed inference state with synthetic data.
- [~] Integrate opt-in live captions, provisional speakers, summary excerpts, possible actions/decisions and question retrieval. Windows signed-in interaction pending. Computer Use denied access to the desktop executable. Check both Start paths, permission cancellation, pause/resume, window restore, session reset and unavailable models.
- [x] Exercise fresh and resumed two-track native transfer against loopback HTTP fixtures. Verify saved ETags, skipped completed tracks, size confirmation, corrupt state handling and retained local media after interruption.
- [~] Verify desktop audio and upload continuity. Automatic playback loopback, silence padding and missing-ETag selection implemented. Synthetic two-device Windows capture and real desktop multipart interruption/resume through final transcript still pending.
- [x] Measure a two-minute paced native synthetic replay including concurrent mic speech. All 20 remote turns matched, 0 preview blocks dropped, 10/255 remote and 0/60 mic word errors. See [method and limits](../docs/live-ai.md).
- [ ] Measure longer, varied synthetic calls including noisy speech, device changes and dashboard display latency. Evaluate generated answers and summaries separately from local excerpt retrieval.

## Phase 4: Meeting review UI
- [x] Test native close rules for hiding both idle windows and preserving active or paused recording controls. Native build and 11 Rust tests passed.
- [ ] Verify on Windows that Close hides both idle windows, tray click restores the bar, the arrow reopens the dashboard, tray Open restores both and Quit exits. Repeat with minimized and off-screen windows. Live interaction pending.
- [x] Replace the placeholder with the reference dashboard, sidebar, calendar, history, analysis, review tabs and settings. Separate sample data from signed-in meeting and transcript requests.
- [ ] Meeting list: inbox, past meetings cards with status
- [ ] Transcript view: timestamped segments, speaker labels (editable), click-to-seek playback
- [ ] Audio playback: play recording, seek to timestamp
- [ ] Summary view: AI-generated meeting summary with decisions and action items
- [ ] Tasks view: editable task list extracted from transcript
- [ ] Q&A chat: ask questions about the meeting with timestamp-cited answer

## Phase 5: Intelligence and sync
- [ ] AI summaries: LLM-powered summary generation (decisions, action items, topics)
- [ ] Task extraction: identify action items from transcript with assignee inference
- [ ] Q&A engine: RAG over transcript embeddings with timestamp citations
- [ ] Calendar sync: Google Calendar OAuth, event import, meeting detection prompts
- [ ] pgvector embeddings: sentence-transformers chunks for semantic meeting search

## Phase 6: Workspace and hardening
- [ ] Team workspaces: workspace ownership, member roles, shared meeting library
- [ ] Cross-meeting search: semantic search across all meetings in a workspace
- [ ] Security hardening: TLS, RLS validation, audit events, token storage, secret management
- [ ] Reliability: resumable uploads, crash recovery, worker retries, monitoring
- [ ] Performance: transcription speed benchmarks, diarization runtime, large file handling
- [ ] Installer: Windows MSI/NSIS installer with auto-update
- [ ] Pilot release: controlled beta with real users
