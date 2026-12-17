# Decisions

## 2026-12-18: Phase 3B measurement and transfer recovery

Measure live caption delay from both predicted speech boundaries to native availability. Assign synthetic captions by greatest overlap because ASR can include leading silence across a reference boundary. A paced two-track replay exercises the queue separately from the faster unpaced smoke check. Keep these results distinct from Windows hardware, UI and post-upload timing.

Keep the existing resume JSON format but publish it through a temporary file and rename. Refuse corrupt state instead of registering again. Require a nonempty part ETag and matching server-verified object size before reporting success. Use loopback HTTP for repeated failure injection without modifying remote data.

## 2026-12-18: Optional local live assistance alongside final processing

The user requested both live and post-meeting AI. This supersedes the 7 December exclusion of live transcription. Keep the existing encrypted capture and post-upload pipeline independent. A bounded PCM copy feeds one offline Docker process per opted-in session, avoiding a public audio stream, new server credentials and persistent live artifacts. Raw audio never goes through React. Prefer dropping preview blocks to delaying the recording writer.

Use Whisper Tiny INT8 for live work because the Small CPU configuration missed even the post-meeting deadline. Keep Small and the full Community-1 pipeline for final review. Live voice embeddings, MiniLM excerpts and English cue phrases provide provisional assistance without a hosted model or new generation service. Full generative assistance and sustained latency remain unverified. A network WebSocket service and GPU deployment were deferred. Local Docker Desktop is a development constraint.

Use Windows playback loopback for automatic system capture to avoid duplicating the microphone. Align silent output gaps with the microphone sample clock. Correct the inverted ETag check so the post-session uploader attempts missing parts. Both need live desktop verification.

Format: date, decision, why, alternatives rejected.

## 2026-12-07: Project pivot from PCare to Owlie.ai
**Why:** User uploaded Owlie.ai system design documents, workflow diagram, architecture diagram, and UI mockup. The project direction changed from a diagnostic centre desktop app (PCare) to an AI meeting desktop companion (Owlie.ai).
**Rejected:** Continuing PCare as the primary project. All PCare docs (PRD, architecture, database, uiux) were rewritten for Owlie.ai. PCare reference retained in CLAUDE.md history.

## 2026-12-07: Windows 10/11 first; Tauri + React + TypeScript + Rust
**Why:** Owlie.ai is a desktop companion. Tauri provides lightweight packaging and native Rust integration for WASAPI audio capture. React + TypeScript shares UI code between desktop and future web workspace.
**Rejected:** Electron (heavier, Rust audio capture harder), WPF (web workspace reuse harder), pure WinForms (modern UI limitations).

## 2026-12-07: FastAPI backend with modular monolith
**Why:** FastAPI integrates naturally with Python AI tooling (faster-whisper, pyannote.audio, FFmpeg). Modular monolith keeps deployment simple for MVP; microservices add complexity without benefit at this stage.
**Rejected:** Node.js backend (Python AI ecosystem is stronger), microservices (too early, one team), gRPC only (REST is sufficient for MVP).

## 2026-12-07: Supabase as data platform
**Why:** PostgreSQL + Auth + private Storage + RLS in one managed platform. Supabase Auth handles JWT validation. Private Storage with signed URLs handles uploads. pgvector available for later semantic search.
**Rejected:** Self-hosted PostgreSQL + own auth (more ops burden), AWS S3 + Cognito (complexity), Firebase (less suitable for relational data and RLS).

## 2026-12-07: Celery + Redis for background workers
**Why:** Transcription and diarization are long-running. Celery + Redis provides job queuing, retries, and idempotency. Workers scale independently from the API.
**Rejected:** FastAPI BackgroundTasks (no retry/queue), AWS Lambda (serverless not suitable for long-running AI jobs), RQ (less mature than Celery).

## 2026-12-07: faster-whisper + pyannote.audio for speech AI
**Why:** faster-whisper is faster than OpenAI Whisper with comparable accuracy. pyannote.audio is the standard open-source diarization library. Both run locally on CPU/GPU.
**Rejected:** OpenAI Whisper API (cost, latency, data leaves our control), commercial diarization APIs (cost, dependency).

## 2026-12-07: Consent-first capture design
**Why:** Meeting audio can contain confidential or personal information. Privacy and security are core requirements. Explicit user action and visible recording state are required. Detection only prompts; it never silently records.
**Rejected:** Auto-start on detection (privacy risk), background recording (legal/compliance issues).

## 2026-12-07: Post-session transcription and diarization for MVP
**Why:** Post-session processing is more stable than live streaming. Reduces the need to solve streaming model orchestration immediately. Live transcription can be added as a separate enhancement.
**Rejected:** Real-time transcription in MVP (complexity, reliability risk), live diarization (accuracy concerns).

## 2026-12-07: No platform APIs required for MVP
**Why:** WASAPI loopback captures audio available to the Windows device without needing Zoom/Teams/Meet API access. Platform integrations are optional future enhancements.
**Rejected:** Zoom/Teams/Meet bot integration (complex, requires platform permissions, not needed for MVP audio capture).

## 2026-12-08: SaaS auth — Supabase Auth (email + Google OAuth) with JWT-validated backend
**Why:** Owlie.ai is a SaaS app: every user signs in with their own account (Supabase Auth: email/password + Google OAuth PKCE). The FastAPI backend validates the user's Supabase JWT via JWKS (`app/core/auth.py` `get_current_user`), and Postgres RLS enforces per-user/per-workspace access. The desktop client only ever holds the publishable key + the user's JWT.
**Rejected:** Self-hosted user table with bcrypt (duplicates Supabase Auth, more ops), API-key-based client auth (no per-user identity, breaks RLS).

## 2026-12-08: Alembic for migrations (replaces EF Core migrations note)
**Why:** The backend is Python/FastAPI, so schema is managed by Alembic + SQLAlchemy models (`Back-end/app/core/models.py`, `Back-end/migrations/versions/`). The docs previously said EF Core migrations — that was carried over from the .NET solution wording and is inaccurate; the .NET projects (`Owlie.Core`) hold business rules only, not the DB.
**Rejected:** Hand-written SQL files only (no ordering/upgrade-downgrade, no autogenerate), EF Core (not part of this stack).

## 2026-12-08: Repo layout — `Back-end/` and `Front-end/` top-level folders
**Why:** User requested the FastAPI service live in `Back-end/` and the Tauri app in `Front-end/`. `Owlie.sln` now points at `Back-end/Owlie.Core` and `Back-end/Owlie.Core.Tests`.
**Rejected:** A single `src/` folder mixing languages (the old layout).

## 2026-12-09: Multipart resumable upload — server-orchestrated S3, client presigned parts
**Why:** A 2-hour meeting is hundreds of MB; whole-file re-upload on a dropped wifi connection is unacceptable. S3 multipart (8 MiB parts, `CompleteMultipartUpload`) resumes from the last completed part. Supabase exposes an S3-compatible API; the backend signs part-PUT URLs with the service role (SigV4, stdlib-only — boto3 deliberately not added), so the client never holds AWS credentials. The same `upload-plan` endpoint doubles as the resume hook: re-calling it with an `uploadId` re-mints part URLs. Verification = HEAD Content-Length against the recorded `size_bytes`; full-sha256 verification is deferred to Phase 6 hardening (stated in `recordings.py`).
**Rejected:** AWS S3 directly (platform decision is Supabase), single-PUT signed URL (no resume), streaming chunked HTTP to FastAPI (no resume, memory pressure on the server), adding `aioboto3` (~90 lines of stdlib SigV4 is enough).

## 2026-12-09: Session key custody — wrap and store server-side (migration 0002)
**Why:** Phase 3 workers must decrypt recordings to transcribe; keeping the key device-only would block the pipeline. At `POST /meetings` the client sends the raw 32-byte AES key per track; the backend wraps it with `KEY_ENCRYPTION_KEY` (AES-256-GCM, server-side env var) into `recordings.encrypted_key`. Raw key never persisted; only the wrapped form.
**Rejected:** Key stays on device (blocks Phase 3), plain-text key column (leak blast radius), per-user KMS key (Supabase has no customer-managed KMS).

## 2026-12-09: One recording row per track
**Why:** Sessions capture two tracks (system + mic) that differ in sample rate/duration and upload independently; a single row per meeting couldn't hold two storage paths or two keys. `recordings (meeting_id, track)` is unique; `track in ('system','mic')` (migration 0002).
**Rejected:** JSON array of tracks on one row (no per-track S3 state, awkward uploads).

## 2026-12-09: Minimal sign-in in the main window (early slice of Phase 4)
**Why:** Uploads need a Supabase user JWT, but the client had no auth (Phase 4/6). A minimal sign-in (email/password via the backend auth router, token persisted locally) unblocks end-to-end upload testing without waiting for Phase 4.
**Rejected:** Service-role token baked into the client (breaks RLS, ships a server secret), full Phase 4 auth screens now (scope creep).

## 2026-12-17: Dedicated S3 signing keys
The access ID appears in every presigned URL. Use the generated S3 key pair in the Tokyo region. Reject service-role or secret API keys as access IDs because they would grant privileges beyond the requested upload. This supersedes the service-role signing note from December 9.

## 2026-12-17: Recording object names and track identity
Generate the filename from the meeting UUID and validated track below the authenticated user's directory. A nested meeting folder violates the two-part path requirement. The desktop uses the response's track field instead of guessing from the filename. Preserve previously stored keys.

## 2026-12-17: Meeting lifecycle and private downloads
PATCH accepts a trimmed title of 1 to 255 characters. Ownership, workspace and processing state cannot be changed through this endpoint. DELETE sets deleted_at and records an audit event in the same transaction. Restricting reads in both FastAPI and RLS keeps direct REST reads consistent.

S3 uploads can have null storage owner_id. POST /api/v1/recordings/{rec_id}/download-url checks the active meeting owner and completed upload, then signs the exact stored path for GET. Responses use Cache-Control no-store. Treat the URL as a bearer credential. Previously issued URLs can remain usable until their five-minute expiry. This avoids rewriting storage metadata or broadening storage policies.

## 2026-12-17: Durable speech processing
Use PostgreSQL as the durable job queue and Redis to deliver IDs to Celery. A periodic dispatcher avoids publishing from an uncommitted upload transaction and avoids exposing Redis to the host. Meeting-level work prevents separate transcripts for mic and system tracks. Store word boundaries during a partial result to support diarization retry without repeating ASR. Preserve renamed speakers by meeting and speaker key.

New encrypted chunks prefix each nonce with the track number. This removes cross-track counter collisions while preserving the previous file layout. Legacy chunks remain readable. Reconstruct frame timing from interleaved PCM channel counts.

Run CPU inference locally in the Linux worker with the multilingual small model. Separating model packages keeps the API lightweight. A GPU deployment needs its own compatible runtime and benchmark.

## 2026-12-17 Google sign-in on Windows

Use the default browser with Supabase Google OAuth and PKCE S256. A fresh verifier stays in Rust until exchange. A loopback listener accepts the Supabase code for three minutes. A fixed address permits an exact redirect entry and avoids registering a custom URL scheme. Embedded Google sign-in and a client secret in the desktop bundle were rejected. The existing desktop session expires with its access token. Only the email is returned to React. Google Calendar permissions are separate.

## 2026-12-17 Community-1 checkpoint loading

The Community-1 checkpoint stores Problem, Resolution and Specifications alongside model weights. Allow only those pyannote descriptors within the model load context. This fixes PyTorch 2.8 deserialization while retaining restricted loading and avoiding a global unsafe pickle override.

## 2026-12-17 Closing the desktop workspace

Close hides the idle floating bar together with the main window. Keeping the webviews alive preserves navigation and allows reopening from the tray. A recording or paused session keeps the bar visible to protect access to Stop. Tray Quit remains the full exit action.

## 2026-12-17 Synthetic speech evaluation

Report both full-clip DER and a separate speech-activity estimate. The synthesizer adds silence inside and after sentences. Counting all of that silence as voiced speech overstates missed speech. Keeping both measurements visible documents this effect. Model predictions never define the reference labels. Use the existing torchaudio and pyannote.metrics packages in the worker.
