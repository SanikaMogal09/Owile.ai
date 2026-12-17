# Owlie.ai project guide

These instructions apply throughout the repository. Owlie.ai is a Windows 10/11 desktop companion for authorized meeting capture and post-session review. The MVP uses local audio capture. Live transcription, meeting bots and automatic recording are outside scope.

## Start each task

1. Read [the task tracker](plans/task.md) and [the working style](docs/ponytail.md). Follow the user's requested scope. Check the working tree and preserve existing work, including untracked files.
2. Read the relevant sections of [product requirements](docs/PRD.md), [architecture](docs/architecture.md), [UI behavior](docs/uiux.md) or [database rules](docs/database.md). Check [decisions](docs/decisions.md) for rationale and [changelog](docs/changelog.md) for history. [CLAUDE.md](CLAUDE.md) contains companion instructions.
3. Trace the actual callers, implementation and tests before editing. Treat plans and design documents as intended behavior. Flag material discrepancies and ask when a product decision is needed.
4. Give a short plan for substantial changes. Work one module at a time. Keep the final report brief and include checks run, failures and remaining gaps.

Use Ponytail in full mode when available. Otherwise apply its rules directly. Skip speculative work, reuse existing code, then prefer standard libraries, platform features and existing dependencies. Add only the code needed. Fix shared behavior at its source. Avoid single-use abstractions and new frameworks without approval. Mark deliberate shortcuts with a `ponytail:` comment explaining the limit and when to revisit it. Preserve validation, accessibility, consent, security and recovery. Ignore legacy PCare, medical, WPF and EF Core examples.

## Where changes belong

| Area | Entry points and responsibilities |
| --- | --- |
| Desktop UI | `Front-end/src/App.tsx` selects `ToggleBar.tsx` or `Home.tsx` by Tauri window label. Keep UI state consistent with native commands and events. Preserve the existing cream/sage palette, keyboard access, accessible labels and reduced motion. |
| Native desktop | `Front-end/src-tauri/src/lib.rs` owns tray, windows and IPC. `session.rs` owns device selection, capture, timing and encrypted buffering. `upload.rs` owns desktop auth and multipart transfers. Keep audio streams on their worker thread. |
| API | Run from `Back-end/`. `app/main.py` registers FastAPI routes under `/api/v1`. Use `app/routers/` for HTTP handlers and `app/core/` for authentication, configuration, persistence, key wrapping and storage. Avoid the older partial tree in `Back-end/Owlie.Service/`. |
| Data | Supabase Auth, PostgreSQL and private Storage. SQLAlchemy models live in `Back-end/app/core/models.py`. Alembic owns schema evolution. |
| .NET | `Owlie.sln` contains `Back-end/Owlie.Core` and `Back-end/Owlie.Core.Tests`. Both are scaffolds for shared business rules and xUnit tests. Keep business rules out of React. |

### Implementation gaps to check before building on them

- Follow [the task tracker](plans/task.md) for verification. `Home.tsx` and `Workspace.tsx` use labeled examples when signed out. Keep authenticated meetings and transcripts separate from sample data. Close hides the desktop window. Only tray Quit exits.
- Supabase is in Tokyo (`ap-northeast-1`). Use dedicated `S3_ACCESS_KEY_ID` and `S3_SECRET_ACCESS_KEY` for server-side signing. Never substitute API keys. Read required settings from `Back-end/.env` without displaying values. Filter validation errors and command output for secrets. Keep the management token outside application settings.
- Phase 3 workers live in `Back-end/app/workers/`. Read [worker operations](docs/phase3.md) for Compose setup, job recovery, API behavior and gated model access. For processing, unwrap the session key server-side and authenticate/decrypt the custom chunks before FFmpeg normalization. Run faster-whisper and pyannote.audio off the request path, align by time overlap and persist results idempotently. Review, intelligence and workspace features follow in later phases.

## Preserve these contracts

- **Consent.** Only explicit Start may begin capture. Detection may prompt or be dismissed. Keep recording visible, with elapsed time and accessible pause, resume and stop controls. Pause excludes audio and elapsed time. Use synthetic meeting data only, including in tests, screenshots and logs.
- **Recovery.** Preserve separate system and microphone tracks, sample timing and AES-256-GCM chunk format. Missing `DONE` indicates an unfinished session. Keep recoverable data after interruptions. Local session `key` and `auth.json` files are sensitive. Never print, commit or copy their contents into fixtures.
- **Upload.** Register with `POST /api/v1/meetings`. Store one recording per meeting and track, wrapping keys with server-side `KEY_ENCRYPTION_KEY`. For each recording, request `upload-plan`, PUT 8 MiB parts using short-lived URLs, then call `complete`. Preserve upload IDs and ETags in `upload_state.json` for retries. Completion checks object size via HEAD. Full SHA-256 verification is deferred. Only clean up local media after verified success for all tracks.
- **Access.** Validate user JWTs via JWKS in `get_current_user`. Check ownership or authorized workspace membership on every read and write, including signed access and search. Preserve RLS and private buckets. Use HTTPS outside local development. Keep privileged credentials server-side and out of logs, responses and source. Document variable names in `Back-end/.env.example` with placeholders only.
- **Records.** Store UTC and localize for display. Soft-delete meeting records only. Audit sensitive changes in `audit_events`. Keep transcript ranges ordered (`start_ms <= end_ms`) and speaker references within the same meeting. Guard against duplicate job completion.
- **Schema.** Update models, add a revision in `Back-end/migrations/versions/`, and keep dashboard SQL in sync. Check both `001_initial_schema.sql` (including RLS and Auth foreign keys) and `0002_recordings_upload.sql`. Avoid applying overlapping DDL twice. Update the database and decision docs. Use read-only remote checks unless mutations are explicitly authorized.

## Run and verify

Run commands from the indicated directory with project dependencies installed. The root npm package has no desktop scripts.

| Directory | Commands |
| --- | --- |
| `Front-end/` | `npm run tauri dev` for desktop development. `npm run build` checks TypeScript and builds Vite. |
| `Front-end/src-tauri/` | `cargo check`, `cargo test --lib` and `cargo build` for native changes. |
| `Back-end/` | Python 3.11+. Start with `python -m uvicorn app.main:app --reload`. The desktop defaults to `http://127.0.0.1:8000`. |
| `Back-end/` | `python -m pytest --ignore=tests/test_supabase.py` for local tests. Full `python -m pytest` includes a live Supabase connectivity probe requiring network and credentials. |
| Repository root | `dotnet build Owlie.sln` and `dotnet test Owlie.sln` with .NET 8. |

Do not run `Back-end/_live_integration.py` as a routine test. It creates and deletes remote users and storage objects. Confirm authorization and the target project first.

Leave a runnable check for nontrivial logic. Test affected layers together, especially IPC payloads, authorization failures, interrupted uploads and retry behavior. For UI changes, exercise the relevant desktop windows. Distinguish mocked tests from live integration and hardware checks.

Update the tracker and changelog for implementation work. Record decisions with date, rationale and alternatives. Review the diff for unnecessary complexity before closing a phase. After each specific task, change its checkbox in `plans/task.md` from `[ ]` or `[~]` to `[x]` only when the required builds, tests and relevant live checks pass. Leave incomplete work open and record the blocker. Split mixed tasks when only part is verified.
