# Owlie.ai project history and technical handover

> **Subsequent change on 18 December 2026.** This historical snapshot predates the user's decision to include both live and post-meeting AI. See [Live AI](live-ai.md) for the opt-in implementation and [the current tracker](../plans/task.md) for Phase 3B. The native ETag branch and automatic playback routing described below were subsequently changed. Desktop integration checks remain open.

**Snapshot 18 December 2026 · Windows desktop MVP · application version 0.1.0**

Start with [the portable context](PROJECT_CONTEXT_SUMMARY.md) for a new conversation. For implementation work read [AGENTS.md](../AGENTS.md), [the tracker](../plans/task.md), [working style](ponytail.md) and [CLAUDE.md](../CLAUDE.md) first. This is a dated reconstruction. The tracker remains authoritative for recorded task status.

**Decision for the next developer.** Treat the live backend and the native uploader as separate verification targets. Inspection of [upload.rs](../Front-end/src-tauri/src/upload.rs#L381) reveals a reversed missing-part condition. Verify this before depending on a desktop upload for the Phase 3 benchmark. Phase 3 still has one tracked blocker, the five-minute deadline. Phase 4 is partly usable. No production release is established.

### Evidence and limits

- **Recorded** means documented by [changelog](changelog.md), [decisions](decisions.md), [worker operations](phase3.md), the tracker or available conversation. **Implemented** means visible in this source snapshot. **Verified** identifies a check and its scope. **Proposed** identifies a recommendation with no implementation claim. A checked task can still have a current defect.
- Git inspection found an unborn `main`, zero commits across refs and zero tracked files. There are no commit hashes, diffs or tags to cite. Paths refer to the working tree. Preserve untracked work. Do not assume another checkout contains these files. No previous account chat archive was available. The source system-design PDF and diagrams cited by the PRD were unavailable as standalone originals. The HTML reference is present. Generated caches, vendor trees, builds and private credential contents are outside this account. One temporary backend folder was inaccessible during initial discovery.
- Evidence reviewed includes the project Markdown, manifests, application sources, SQL and revisions, tests, evaluator, local tool and hardware metadata, prior test output in this conversation and read-only database catalog queries. No real meeting content is required. No application, configuration, task or infrastructure changes were made for this handover.
- Sections 1–5 cover product, history, architecture and all 68 tracker entries. Sections 6–10 describe code and contracts. Sections 11–13 cover verification, Phase 3 and decisions. Sections 14–18 cover operations, roadmap, setup and transfer.

## 1. Project overview

**Owlie.ai** helps professionals recover decisions, commitments and speaker context from meetings held across Teams, Zoom, Meet and similar applications. A Windows 10/11 user explicitly starts authorized local capture. The companion keeps recording controls visible, uploads encrypted tracks after stopping and processes speech asynchronously. Individuals need a searchable history, team leads need decisions and assigned work, and small teams eventually need a shared library.

| Priority | Functional requirement | Intended outcome |
|---|---|---|
| P0 | Floating tray companion, device selection, optional detection prompts, explicit consent, distinct playback and mic tracks, pause/resume/stop | A visible, recoverable recording with an accurate pause-free timeline |
| P0 | Encrypted local buffering, authenticated resumable transfer, private media, post-session speech and speaker turns | Ordered timestamped words or segments, anonymous speaker labels and processing state |
| P0 | Meeting history, within-meeting search, audio playback, seeking, speaker corrections | Find and replay the relevant passage |
| P1 | Summaries, decisions, action items, editable tasks, cited answers, read-only Calendar import | Follow up on decisions with evidence |
| P2 | Web workspace, owner/member roles, shared history, transcript editing and semantic discovery | Authorized collaboration across meetings |

[PRD](PRD.md) and [UI specification](uiux.md) set the following non-functional goals. Display the bar within two seconds of launch. Keep it responsive during capture and upload. Target playback within two seconds of selecting a segment. Deliver a timestamped, speaker-labeled 30-minute meeting within five minutes after upload. Survive outages, preserve unfinished sessions and deny cross-user access. Preserve keyboard access, accessible labels, reduced motion, UTC persistence and localized display. Long transcript virtualization is a design goal. These are requirements, with verification detailed below.

The expected product is a distributable Windows companion backed by private processing and eventually a shared web library. MVP exclusions include meeting hosting, bots, automatic recording, live transcription, macOS, guaranteed code switching beyond model capability and advanced enterprise administration. Detection may only prompt. Never infer consent from an open app.

## 2. Original project plan and evolution

The [architecture](architecture.md) describes seven build steps starting with shell and session reliability. The tracker adds a foundation phase, groups capture and reliability into Phase 1, and includes workspace work with release hardening. The PRD cites a system design dated 5 December 2026. The first recorded project decision here is 7 December. Earlier milestones cannot be reconstructed more precisely.

| Date or stage | Intended milestone | Recorded evolution and reason |
|---|---|---|
| 7 Dec | 0 · architecture and tools | PCare work was superseded by an authorized meeting companion after new design materials. Ignore legacy clinical examples and narration. Windows-first Tauri, FastAPI and Supabase selected. |
| 8 Dec | 1 · tray and capture | Two webviews share one bundle. Encrypted dual-track capture moved to a dedicated Rust thread because audio handles are thread-bound. Project reorganized into `Front-end` and `Back-end`. |
| 8–9 Dec | 2 · identity, data and transfer | User-scoped SaaS login moved earlier to enable authenticated uploads. Separate rows reflect different devices and rates. Server key wrapping enabled later transcription. Multipart resume replaced a whole-file transfer design. |
| 17 Dec | 2 · deployment verification | Dedicated S3 credentials superseded the older service-role signing note. Path format, JWT validation, soft deletion, audit and signed downloads were refined after live failures. Google PKCE completed with user confirmation. |
| 17 Dec | 3 · post-session speech | Track-specific nonces and frame timing corrected. Durable meeting jobs replaced reliance on per-recording processing. Missing speaker models now permit partial transcripts. Synthetic scoring and recovery checks added. CPU deadline missed. |
| 17 Dec | 4 · review | Supplied desktop reference guided the dashboard rebuild. Signed-out examples and signed-in requests were separated. Window close semantics preserve active controls. UI work overlapped Phase 3. |
| Future | 5 · intelligence and sync | Use aligned transcripts for extraction, retrieval and citations. Calendar consent is separate from login. |
| Future | 6 · collaboration and delivery | Shared access, cross-meeting search, operational safeguards, installer and pilot. |

The tracker describes milestones as they stand now. No earlier tracker revisions survive in Git. Requirements such as best-effort app detection and local cleanup remain relevant even when a tracker row does not mention them.

## 3. Complete technology stack

| Layer | Versions and sources | Selection and boundaries |
|---|---|---|
| UI | [package.json](../Front-end/package.json), package-lock.json. React and React DOM ^19.1.0, TypeScript ~6.0.3, Vite ^8.0.16, React plugin ^6.0.2, Tauri JS API/CLI/opener ^2 | Shared component model for desktop and possible web reuse. Vite strict port 1420. Local CSS, Inter and Fraunces fonts. |
| Windows host | [Cargo.toml](../Front-end/src-tauri/Cargo.toml), Rust edition 2024, Tauri 2 with tray and icons, opener 2, cpal 0.15, aes-gcm 0.10, UUID 1 v4, serde/serde_json 1, reqwest 0.12 with rustls, SHA-2 0.10, base64 0.22, Tokio 1 | Lightweight native Windows integration, WASAPI through cpal, worker-thread audio and native HTTP. Release profile uses LTO, one codegen unit, level 3 optimization and abort on panic. |
| API | [pyproject.toml](../Back-end/pyproject.toml), Python ≥3.11, FastAPI ≥0.111, Uvicorn standard ≥0.30, Pydantic/settings ≥2, email-validator ≥2, HTTPX ≥0.27, Supabase ≥2, python-jose with cryptography ≥3.3 | Python modular monolith keeps speech integration close. Supabase handles user passwords. passlib/bcrypt and python-multipart are declared, while recording bytes go directly to Storage. |
| Data | Supabase Auth, PostgreSQL, private S3-compatible Storage in Tokyo. SQLAlchemy asyncio ≥2, asyncpg ≥0.30, psycopg2-binary ≥2.9, Alembic ≥1.13, python-dotenv ≥1 | PostgreSQL combines relational state, transactions and RLS. API uses async sessions. Worker transactions use the synchronous driver. |
| Queue and media | Celery ≥5.4, redis Python ≥5, Redis 7 Alpine, Docker Compose, Python 3.11 slim Bookworm, FFmpeg and libgomp1 from apt | CPU inference runs outside requests. Database persists work when broker messages disappear. FFmpeg version is not pinned. |
| Speech | [requirements-worker.txt](../Back-end/requirements-worker.txt) pins faster-whisper 1.2.1, pyannote.audio 4.0.2, torch and torchaudio 2.8.0+cpu, torchcodec 0.7.0, huggingface-hub <1 | Local inference and cached weights avoid sending meeting audio to a hosted speech API. Community-1 is gated. |
| Tests and scaffolds | pytest ≥8, pytest-asyncio ≥0.23, Rust built-in tests, .NET 8, xUnit 2.9.3, test SDK 17.12.0, VS runner 3.0.0, Windows System.Speech | .NET holds a placeholder class and always-passing sanity test. No production .NET processing path. Root npm dependency `@supabase/server` ^1.10.0 supplies no desktop scripts. |
| Future | Google Calendar API, Ollama/open models, LangChain, Sentence Transformers, pgvector | Architectural intentions. Config names and UI tabs do not establish working services or final model selections. |

Ranges are manifest constraints. Observed development tools include Node 25.9.0, Rust 1.100.1, .NET SDK 8.0.403, Python 3.13.1, Docker CLI 28.4.0 and Compose 2.39.2. The existing Python environment reported FastAPI 0.165.2, SQLAlchemy 2.1.10, Pydantic 2.14.4, Celery 5.7.0, Supabase 2.34.1, HTTPX 0.28.1, cryptography 51.0.1, Alembic 1.20.1 and pytest 9.2.0. These observations do not pin a fresh install. CLAUDE.md records Supabase CLI 3.6.0. No current CLI authentication was tested.

## 4. System architecture

```mermaid
flowchart LR
  User[Windows user] --> UI[React main and toggle bar]
  UI <-->|Tauri commands and events| Host[Rust host]
  Host -->|explicit Start| Audio[cpal capture thread]
  Audio --> Local[Encrypted session folder]
  Local --> Host
  Host -->|JWT and JSON| API[FastAPI /api/v1]
  Host -->|browser PKCE| Auth[Supabase Auth]
  Auth <--> Google[Google sign-in]
  API <-->|exchange and JWKS| Auth
  API <-->|metadata and durable jobs| DB[(PostgreSQL)]
  API -->|SigV4 initiate complete HEAD| Store[(Private Storage)]
  Host -->|presigned part PUT| Store
  Beat[Celery beat and dispatcher] -->|scan due jobs| DB
  Beat -->|job IDs| Redis[(Private Redis)]
  Redis --> Worker[Celery speech worker]
  Worker <-->|claim renew publish| DB
  Store -->|signed encrypted GET| Worker
  Cache[(Model volume)] --> Worker
  Worker --> Mix[Decrypt and FFmpeg]
  Mix --> ASR[Whisper words]
  ASR --> Diar[Community-1 and alignment]
  Diar -->|atomic results| DB
  DB -->|owner-scoped review via API| API
```

The diagram shows intended service connections. Section 7 documents the desktop part PUT defect found during source review. The worker runs both inference stages on the normalized recording. Diarization uses the waveform and alignment uses both outputs.

```text
Owlie.sln                       .NET library and sanity tests
AGENTS.md, CLAUDE.md            operating rules
plans/task.md                   recorded completion
docs/                           requirements, design, decisions, checks, worker runbook
Front-end/
  src/                          React components, data mapping, CSS and icons
  public/fonts/                 local font files and license
  src-tauri/
    src/main.rs, lib.rs         native entry, windows, tray, IPC, session mutex
    src/session.rs              capture, timing, encrypted chunks, recovery listing
    src/oauth.rs, upload.rs     browser callback, account, API and transfer state
    capabilities/, tauri.conf.json   window access and packaging
Back-end/
  app/main.py                   FastAPI assembly and lifespan
  app/core/                     settings, identity, SQL, models, key wrapping, signing
  app/routers/                  auth, health, meetings, recordings, processing
  app/workers/                  celery_app, jobs, audio, speech
  migrations/versions/          Python revisions alongside dashboard SQL in migrations/
  tests/, tools/                pytest and synthetic speech evaluation
  Dockerfile.worker, compose.yaml, requirements-worker.txt
  Owlie.Core/, Owlie.Core.Tests/   .NET scaffolds
  Owlie.Service/                old partial service, avoid for active API work
  _live_integration.py          mutating live test, excluded from routine checks
```

**End-to-end path.** The signed-in user presses Start. The bar requests native capture. Stop finalizes the session and calls native upload. FastAPI registers the client UUID, wraps the session key and grants limited part URLs. Storage receives encrypted bytes. Final size verification for every registered track creates the meeting job in the same database transaction. Beat redispatches eligible IDs, a worker claims one and publishes results. The main window polls meetings and fetches ordered transcript pages through native IPC. Private audio playback and generated intelligence still need additional work.

## 5. Phase-wise development history

IDs below are handover references assigned in tracker order. Each row corresponds to one checkbox. Percentages count checked rows equally. They measure neither effort nor readiness. “Done” preserves the tracker even where current verification is weaker. Tests marked historical come from the changelog or tracker. Future acceptance checks are recommendations derived from the requirements.

### Phase 0 · Foundation · 5/5 · 100%

Goal and exit condition were an agreed architecture, product documents and runnable toolchain. The original four-project description became two .NET projects plus independent desktop and Python folders. Setup is recorded complete. Version history is the outstanding operational risk.

| Task ID | Task Description | Status | Implementation Details | Testing Status | Remaining Work |
|---|---|---|---|---|---|
| P0.01 | Architecture baseline | Done | architecture.md consolidates the design | Document present | Original artifacts unavailable |
| P0.02 | Product guides | Done | PRD, UI, database and decisions | Cross-checked | Resolve drift against current code |
| P0.03 | Ponytail conventions | Done | docs/ponytail.md | Rules read | Apply directly when plugin absent |
| P0.04 | Repository and solution | Done | Git initialized, Owlie.sln reorganized | Zero Git commits, .NET sanity historically passed | Review safe baseline separately |
| P0.05 | Install development tools | Done | Node, Rust, .NET and Python | Versions observed | Check PATH on new shells |

### Phase 1 · Desktop capture foundation · 4/4 · 100%

Goal and exit condition were visible user-controlled capture, synchronized encrypted tracks and recoverable interruption. Stream ownership moved off the UI thread. Four initial session tests grew to six. Historical builds and logic checks cannot establish distinct physical inputs on every device.

| Task ID | Task Description | Status | Implementation Details | Testing Status | Remaining Work |
|---|---|---|---|---|---|
| P1.01 | Tray and floating shell | Done | lib.rs and tauri.conf.json | Historical native and UI builds | Live tray matrix in Phase 4 |
| P1.02 | System and mic capture | Done | session.rs input enumeration, cpal I16 streams | Source and build evidence | Validate real device routing and fallback |
| P1.03 | Session lifecycle | Done | Timeline, chunk writer, metadata, DONE | Round trip, truncation, pause, interruption | No complete interrupted-session repair UI |
| P1.04 | Toggle bar | Done | ToggleBar.tsx invokes capture and shows upload errors | Production build recorded | Detection prompts still manual despite original row |

### Phase 2 · Backend foundation · 20/20 · 100% recorded

Goal was per-user sign-in, meeting lifecycle, private storage and restartable uploads with cross-user denial. Historical backend verification closed the phase. The native missing-part finding independently blocks confidence in end-to-end desktop transfers. Preserve the original status until a separately authorized correction and retest.

| Task ID | Task Description | Status | Implementation Details | Testing Status | Remaining Work |
|---|---|---|---|---|---|
| P2.01 | Auth service | Done | main.py, core/auth.py, routers/auth.py | Mocked and historical live login | Session renewal remains |
| P2.02 | Data platform | Done | models.py and migrations | Read-only metadata and prior live tests | Reconcile Alembic before changes |
| P2.03 | Enable Google | Done | Supabase provider | Historical provider check | Recheck on new environment |
| P2.04 | PKCE and callback | Done | oauth.rs, auth.py | Challenge, parsing, loopback, mock exchange and redirect | Keep verifier native |
| P2.05 | Allow exact callback | Done | Supabase redirect list | Historical Google page reached | Preserve fixed port |
| P2.06 | Interactive Google sign-in | Done | System browser with PKCE | 17 Dec session confirmed | No fresh login |
| P2.07 | Sign-out | Done | upload.rs deletes local auth file | User and local absence confirmed | Remote revocation unverified |
| P2.08 | Authenticated dashboard | Done | Home.tsx meeting load | User confirmed no error | Full populated review still needs QA |
| P2.09 | Dedicated signing keys | Done | core/storage.py rejects API key substitution | Offline negative tests | Keep keys server-side |
| P2.10 | RLS, bucket and 0002 | Done | Dashboard schema repair | Prior live check, metadata reconfirmed | Avoid stale 001 replay |
| P2.11 | Private object isolation | Done | Owner-scoped paths | Disposable-user byte round trip and denial | Retest after policy change |
| P2.12 | Membership boundaries | Done | Authenticated role checks | Temporary grants rolled back | No team feature implied |
| P2.13 | REST access | Done | Profile writes and nine reads | Prior REST isolation pass | No added grants needed then |
| P2.14 | PostgreSQL CRUD | Done | Async database path | Historical rollback pass | Skipped in offline run |
| P2.15 | API lifecycle reads | Done | Login, create, list, get | Two users, foreign denied | Retest after authorization changes |
| P2.16 | Rename and soft deletion | Done | PATCH and DELETE with audit | 200, 204, 403 and 404 recorded | Retention policy still open |
| P2.17 | Multipart via S3 | Done | SigV4 PUT, complete, HEAD, GET | Live Python transfer passed | Exercise actual native client |
| P2.18 | Authorized download | Done | Backend signs exact object despite null storage owner | Matching bytes, 300 s, 401/403/404 | Encrypted bytes need playback path |
| P2.19 | Meeting and upload coordination | Done | meetings.py and recordings.py | Historical 13/13 integration checks | Handle uncertain registration outcomes |
| P2.20 | Resume and verify | Done | upload.rs per-track ETags, backend size gate | API checks passed, Rust branch suspect | Reproduce missing-part logic and retry |

### Phase 3 · AI worker pipeline · 17/18 · 94.4%

Goal is durable, authorized, post-upload processing for all registered tracks. Exit requires accurate timestamp and speaker handling, retry safety and the five-minute target. Model access and checkpoint loading were resolved for the recorded fixture. Long input speed remains open. See sections 9, 11 and 12.

| Task ID | Task Description | Status | Implementation Details | Testing Status | Remaining Work |
|---|---|---|---|---|---|
| P3.01 | Track nonces and frame timing | Done | session.rs plus audio.py | Shared Rust/Python fixture | Preserve prefix semantics |
| P3.02 | Legacy and corruption checks | Done | Legacy PCM reconstruction, hash check, uploaded response | Offline decoder and API tests | Native missing-part branch is separate |
| P3.03 | CPU infrastructure | Done | Dockerfile.worker, Compose, model volume | Historical worker ping and model load | No GPU validation |
| P3.04 | Migration 0004 | Done | Durable job and sequence indexes | Applied per log, indexes observed | Keep schema paths aligned |
| P3.05 | All tracks and idempotency | Done | Meeting lock and unique job | Duplicate completions and two-track test | Keep races covered |
| P3.06 | Retry and reclaim | Done | jobs.py dispatch, lease and claim token | Historical PostgreSQL rollback tests | Repeat on concurrency changes |
| P3.07 | Redis restart | Done | Dispatcher resumes committed work | Historical restart with no active work | Loaded restart unmeasured |
| P3.08 | Worker termination | Done | Expired lease reclaimed by new worker | Attempt 2, 19 distinct rows | Test accelerated expiry |
| P3.09 | Download and normalize | Done | audio.py private GET, decrypt, FFmpeg | Synthetic encrypted input passed | Large recordings need stress tests |
| P3.10 | Whisper small | Done | speech.py word timestamps | 19 words and four keywords | Long benchmark open |
| P3.11 | Community-1 | Done | Scoped checkpoint loader and cache | Offline load, isolated four-turn run | Maintain gated access |
| P3.12 | Alignment | Done | Greatest temporal overlap | Ties, transitions, gaps and silence | Add more varied fixtures |
| P3.13 | Atomic publication | Done | jobs.persist and finish | Rollback checks preserved names | Keep same-meeting references |
| P3.14 | Partial results | Done | Saved words and speaker retry | Missing model retained transcript | UI retry integration open |
| P3.15 | Review route ownership | Done | processing.py four owner routes | Second account got four 403s | Revisit for team access |
| P3.16 | Read and deletion | Done | Owner results and deleted protection | Historical retrieval, 404 and cleanup | Preserve audit trail |
| P3.17 | Speech scoring | Done | tools/evaluate_speech.py | 4/4 turns, WER 0/51, DER in section 12 | No real-world threshold established |
| P3.18 | Five-minute result | Open | 30 minutes of synthetic speech | Failed at 301.9 s in ASR | Optimize, rescore and verify full path |

### Phase 4 · Meeting review UI · 2/9 · 22.2%

Goal is a usable review experience from tray through playback, transcript edits and evidence-linked intelligence. The reference design replaced the placeholder. Close behavior is unit tested. Full exit requires live window behavior and working signed-in review with no sample leakage. Generated content depends on Phase 5.

| Task ID | Task Description | Status | Implementation Details | Testing Status | Remaining Work |
|---|---|---|---|---|---|
| P4.01 | Native close rules | Done | lib.rs close_targets and hide_windows | Two tests, native build recorded | Live interaction below |
| P4.02 | Windows tray matrix | Partial | Restore and reposition logic present | Live check pending | Test Close, click, arrow, Open, Quit, minimized and off-screen |
| P4.03 | Dashboard replacement | Done | Home, Workspace, meetings.ts, fonts and CSS | Production build and login confirmation | Keep account data separate |
| P4.04 | Inbox and history | Partial | Partial, cards and account status polling | Meeting area confirmed only | Validate states, durations, empty and error cases |
| P4.05 | Transcript review | Partial | Partial, timed labels, search and export | Read APIs tested | Persist renames and connect seek |
| P4.06 | Playback | Pending | Signed encrypted object only | No player test | Authorized playable media and synchronized controls |
| P4.07 | Summary tab | Pending | Sample or status description | No generated output test | Show actual decisions and actions |
| P4.08 | Task tab | Pending | Local sample interaction | No durable test | Persist edits, assignments and completion |
| P4.09 | Q&A tab | Pending | Sample content | No retrieval test | Ask and navigate to cited evidence |

### Phase 5 · Intelligence and sync · 0/5 · 0%

Goal is grounded meeting intelligence and optional calendar context. No functioning production services for these tasks were found. Existing transcript timestamps and owner boundaries are prerequisites. Acceptance should use synthetic source facts and denial tests.

| Task ID | Task Description | Status | Implementation Details | Testing Status | Remaining Work |
|---|---|---|---|---|---|
| P5.01 | Summaries | Pending | Ollama provider settings only | Pending | Generate decisions, actions and topics from accessible text |
| P5.02 | Task extraction | Pending | Sample UI only | Pending | Extract editable tasks with evidence and uncertain assignees |
| P5.03 | Meeting Q&A | Pending | RAG planned | Pending | Cite correct timestamps and handle unsupported questions |
| P5.04 | Google Calendar | Pending | Account login exists, no event import | Pending | Separate consent, read-only import and dismissible prompts |
| P5.05 | Embeddings | Pending | Sentence Transformers and pgvector proposed | Extension absent in catalog | Design scoped indexing, retrieval and deletion |

### Phase 6 · Workspace and hardening · 0/7 · 0%

Goal is a private shared library and controlled Windows release. Membership tables and resilience primitives exist. No release or team feature acceptance is recorded. Require effective access tests, operational recovery, supported installation and pilot evidence.

| Task ID | Task Description | Status | Implementation Details | Testing Status | Remaining Work |
|---|---|---|---|---|---|
| P6.01 | Workspace roles | Partial | Tables and policies exist | Prior membership checks only | Implement ownership, roles and shared library |
| P6.02 | Cross-meeting discovery | Pending | Depends on scoped embeddings | Pending | Prevent cross-workspace leakage |
| P6.03 | Security | Partial | JWT, RLS, AES and audits exist | Partial controls exercised | TLS, secrets, tokens, retention and audit review |
| P6.04 | Reliability | Partial | Session markers, resume state and job leases | Component tests only | Native retries, crash recovery, monitoring and alerts |
| P6.05 | Performance | Partial | CPU baseline exists | Long benchmark failed | Measure large files, latency, memory and load |
| P6.06 | Installer and update | Pending | Tauri bundling configured | No release evidence | Verify MSI or NSIS, upgrades and rollback |
| P6.07 | Pilot | Pending | No cohort documented | Pending | Controlled beta after release gates |

## 6. Backend implementation

[app/main.py](../Back-end/app/main.py) mounts five FastAPI routers at `/api/v1`, configures credentialed development CORS for localhost ports 1420, 3000, 5173 and `tauri://localhost`, and disposes the SQL engine on shutdown. [core/database.py](../Back-end/app/core/database.py) lazily creates an asyncpg engine with connection pre-ping and non-expiring objects after commit. FastAPI dependencies yield request sessions. HTTP handlers act as controllers and query SQLAlchemy directly. There is no separate application repository layer. The worker has its own synchronous session factory in `workers/jobs.py`.

### HTTP contract

Paths below omit `/api/v1`. `mid` and `rid` represent meeting and recording UUIDs. Health and auth entry points are public. All meeting and recording operations require an authenticated profile and enforce active owner scope.

| Method and path | Router and input | Result and behavior |
|---|---|---|
| GET /health | health.py | Static ok status. Does not probe database, Redis or models. |
| POST /auth/register | auth.py · RegisterRequest, email, password, optional display_name | Supabase sign-up, AuthResponse with session fields. Confirmation-required accounts with no immediate session need verification. |
| POST /auth/login | LoginRequest | Supabase password session, access token, optional refresh token and user ID. Desktop keeps email and access token. |
| GET /auth/oauth/google | No body | Public Supabase base URL for the native browser flow. |
| POST /auth/oauth/google | GoogleExchange with code and code_verifier | DesktopSession with email and access token for Rust. Declined/expired maps to 400, unavailable upstream to 502. |
| POST /meetings | meetings.py · RegisterMeeting containing TrackIn entries | 201, creates Uploading meeting and pending recordings, returns MeetingOut. |
| GET /meetings | Authenticated owner | Active records newest first with recordings and optional JobSummary. No list pagination. |
| GET /meetings/{mid} | UUID | MeetingOut for one active meeting. |
| PATCH /meetings/{mid} | MeetingPatch | Trimmed 1–255 character title only, extra fields forbidden. Locks and audits change. |
| DELETE /meetings/{mid} | UUID | 204, sets UTC deleted_at, cancels queued/running/retrying job, invalidates claim and audits. |
| POST /recordings/{rid}/upload-plan | recordings.py · UploadPlan with positive part_size and optional upload_id | Existing completed size or upload ID, part count, one-based numbers and fresh PUT URLs. ID conflict returns 409. |
| POST /recordings/{rid}/complete | CompleteUpload with upload_id and integer-to-ETag mapping | Checks stored ID, locks meeting, completes multipart, verifies HEAD size, audits, queues once when all tracks uploaded. Size mismatch returns 502. |
| POST /recordings/{rid}/download-url | Uploaded recording | Authorized 300-second signed GET, no-store, audit. Unfinished returns 409. |
| GET /meetings/{mid}/processing | processing.py | JobSummary or waiting_for_upload fallback with zero progress and attempts. |
| GET /meetings/{mid}/transcript | after ≥ −1, default −1. limit 1–500, default 100 | Ascending sequence_no greater than cursor. Returns segments and next_after or null. |
| GET /meetings/{mid}/speakers | UUID | IDs, anonymous keys and optional display names sorted by key. |
| POST /meetings/{mid}/retry | Failed or partial job | 202, queues work, resets attempts, progress and errors, preserves speaker-only mode when applicable, audits. Otherwise 409. |

**Data contracts.** Registration uses the native session UUID as meeting ID, optional title and source_app, ISO start and end strings and track metadata. Each TrackIn carries track, file, rate, channels, format, duration_ms, size_bytes, lowercase 64-hex SHA-256 and a base64 session key. Reject duplicate or unknown tracks, nonpositive size, invalid 32-byte key, rates outside 8–192 kHz and channel counts outside 1–8. The server constructs the object path itself. RecordingOut exposes ID, track, storage path, upload status and size. MeetingOut supplies title, status, dates, recording list and optional job. JobSummary carries status, stage, progress, attempts, language and error_code. Transcript rows carry sequence, start/end milliseconds, text and optional speaker ID.

**Exceptions and boundaries.** [core/auth.py](../Back-end/app/core/auth.py) returns 401 on invalid credentials and 503 on JWKS transport failure. Missing database configuration returns 503. Missing/deleted records return 404, foreign owners 403. Pydantic handles input shape and field bounds. Some parsing, database and Storage errors can propagate. The registration DTO accepts strings for dates, an empty track list is not explicitly forbidden, and positive part size is not capped to the client convention. Check malformed dates, ordering, duplicate session IDs after lost responses and validation-error redaction. Listing does additional recording and job queries per meeting. No production quotas, speaker rename, playable stream, calendar, workspace management or intelligence endpoints were found.

## 7. Frontend and native implementation

| File below Front-end | Behavior and continuation point |
|---|---|
| src/main.tsx and App.tsx | One bundle chooses ToggleBar for the toggle-bar webview and Home otherwise. Tauri IPC is required for functional desktop use. |
| src/ToggleBar.tsx | Hook state idle, capturing, paused, uploading with separate busy/error flags. A signed-out start opens sign-in. Reminder defaults on. Explicit Start invokes native capture with selected names. Half-second display refresh uses elapsed timestamps. Stop finalizes, uploads and signals the library. |
| src/Home.tsx | Sidebar, dashboard, meeting history filters and text search, preview, selected meeting, transcript search by speaker or text, text export, review tabs and account navigation. React state, effects and event cleanup manage refresh. Polls every 20 seconds when visible and on focus. |
| src/meetings.ts | Labeled examples plus real account mappers. Converts dates to local display, maps partial stage to transcript ready, resolves display name then speaker key, retrieves pages up to 500 rows. Preview stops after one page. Full view follows cursors, merging some short adjacent unassigned words. |
| src/Workspace.tsx | Email/Google login and cancellation, device settings, consent reminder, local sessions and confirmed retry for completed sessions, logout, calendar, analysis and sample tasks. Device choices and reminder use localStorage. |
| src/Owl.tsx, Icon.tsx, App.css, toggle.css, fonts.css, index.css | Reference owl, icons, cream/sage styling, local Inter and Fraunces, accessible controls and motion accommodations. Preserve the supplied Desktop Companion HTML design and font license. |
| src-tauri/src/lib.rs | Tray, docking, restore, close suppression, window commands and mutex guarding one active Session. Main starts hidden at 1220×690. Bar is 584×96, transparent, always on top, bottom centered and omitted from taskbar. |
| src-tauri/src/session.rs | Device enumeration, I16 selection preferring mono, stream-thread lifecycle, pause-aware Timeline, encrypted chunk writer, summary and recovery listing. |
| src-tauri/src/oauth.rs and upload.rs | Native browser PKCE, persisted account, API address, multipart state, signed PUT and meeting_data read bridge. |

### IPC and lifecycle

- Window commands are `open_main_window`, `open_toggle_bar` and `hide_main_window`. Native close prevents destruction. Idle main Close hides both windows and cancels pending Google login. Idle bar Close hides only the bar. While capturing, paused or unable to acquire the session lock, protect the bar. Tray left click shows it. Open restores both. Quit exits the process.
- Capture commands are `start_capture`, `pause_capture`, `resume_capture`, `stop_capture`, `capture_status`, `list_input_devices` and `list_sessions`. Native state owns the audio. React controls request transitions. Verify UI reconciliation after failed IPC and window reloads.
- Account and data commands are `login`, `google_login`, `cancel_google_login`, `logout`, `auth_status`, `meeting_data` and `upload_session`. Main sends `request-record` and `account-changed` to the bar. The bar requests `sign-in` or `audio-settings` and signals `library-changed` to main. Rust emits `upload-progress`.
- `meeting_data` permits the list, speakers and transcript resources. It parses UUIDs and adds bearer authorization in Rust. The list carries processing state. Dedicated retry and processing endpoints are not wired through this bridge. An expired session yields a sign-in-again message.
- Signed-out examples cannot be used to fill signed-in history. Summary text can be a status description. Sample tasks and chat are demonstrations. Search currently filters loaded text. Review lines retain formatted time, speaker and text, losing precise offsets and IDs needed for reliable seeking and renaming. Displayed meeting duration uses end minus start and can include pauses. Source is shown as Owlie.ai. Long-list virtualization and complete live window QA remain open.

### Capture and transfer discrepancies

1. [session.rs device selection](../Front-end/src-tauri/src/session.rs#L522) searches input names for Loopback or Stereo Mix and can use DefaultInput for both tracks. Explicit selection by name also sets the loopback flag false. Validate actual content using synthetic playback isolated from the mic, then separate synthetic mic input, including headset changes. A pair of files does not prove distinct sources.
2. [upload.rs part loop](../Front-end/src-tauri/src/upload.rs#L381) constructs a track state before the loop. With an existing entry the outer negation cancels the inner negation around `contains_key`. With no ETag the PUT branch is skipped. With an ETag it is entered. Progress still advances. This is a source-level defect with likely fresh-upload failure, unconfirmed in a running desktop. The Python harness performs its own PUT. Test fresh multi-part data, partial state, expired URLs and restart after one track completed before trusting the native path.
3. The native client reads entire track files into memory. Resume state writes ignore errors and unreadable state falls back to defaults. Final metadata and DONE writes also ignore errors. Check disk-full and response-loss cases. Missing DONE is listed as interrupted and upload refuses it. Recovery detection does not imply a repair or re-finalization flow.
4. Settings explicitly states that recordings are retained after upload. Native success saves state and returns without deleting the session. The PRD expects eventual removal. Decide retention and secure cleanup explicitly. Never remove media or its key before verified success for **all** tracks. Avoid accidental transfer of a prior account's local session after switching accounts.

## 8. Database design

[models.py](../Back-end/app/core/models.py) defines nine application tables. The diagram reflects the Supabase dashboard identity links confirmed in the catalog. The ORM expresses several user relationships through profiles. UUID identity values are shared. Account deletion and ORM cascades need deliberate review before any destructive lifecycle operation.

```mermaid
erDiagram
  AUTH_USERS ||--o| PROFILES : extends
  AUTH_USERS ||--o{ WORKSPACES : owns
  AUTH_USERS ||--o{ WORKSPACE_MEMBERS : joins
  WORKSPACES ||--o{ WORKSPACE_MEMBERS : contains
  AUTH_USERS o|--o{ MEETINGS : owns
  WORKSPACES o|--o{ MEETINGS : groups
  MEETINGS ||--o{ RECORDINGS : stores
  MEETINGS ||--o{ SPEAKERS : labels
  MEETINGS ||--o{ TRANSCRIPT_SEGMENTS : orders
  SPEAKERS o|--o{ TRANSCRIPT_SEGMENTS : attributes
  RECORDINGS o|--o{ PROCESSING_JOBS : legacy_target
  MEETINGS o|--o{ PROCESSING_JOBS : pipeline_target
  AUTH_USERS o|--o{ AUDIT_EVENTS : acts
  WORKSPACES o|--o{ AUDIT_EVENTS : scopes
```

| Table | Key fields, constraints and access patterns |
|---|---|
| profiles | user_id PK tied to Auth, display_name, preferences JSONB and created_at. Created lazily on authenticated API access if missing. |
| workspaces | UUID id, name, owner_id and creation time. User ownership under dashboard SQL. |
| workspace_members | Composite key workspace_id and user_id, role owner/admin/member, created_at. |
| meetings | Client UUID id, nullable owner_id/workspace_id, title, source_app, started_at, ended_at, deleted_at, created_at, status Recording/Uploading/Processing/Completed/Failed. Owner and workspace indexes paired with start time. |
| recordings | UUID id, meeting_id, unique meeting and track system/mic, storage_path, duration_seconds, format, audio_track_metadata JSONB, upload_status, encrypted_key, upload_id, sha256, size_bytes. Media remains in private Storage. |
| speakers | UUID id, meeting_id, speaker_key, display_name, optional mapping_confidence. Unique meeting/key and meeting index. |
| transcript_segments | UUID id, meeting_id, nullable speaker_id, start_ms ≤ end_ms, text, sequence_no. Unique meeting/sequence and meeting/start index. Single speaker FK alone cannot ensure same-meeting membership. |
| processing_jobs | UUID id, nullable recording_id and meeting_id, at least one target, job_type, status, stage, progress 0–100, attempts, scheduling/lease/claim fields, language, retry_speakers, error fields and timestamps. Status index and unique meeting/job_type. |
| audit_events | UUID id, optional actor/workspace, action, resource type and ID, metadata JSONB, created_at. Actor/time index. Resource ID is polymorphic. |

### Migration and live-state history

| Revision | SQL reference in Back-end/migrations | Meaning |
|---|---|---|
| 0001 | 001_initial_schema.sql | Base nine tables, indexes, dashboard Auth FKs and RLS. The Python revision does not reproduce all dashboard identity constraints or policies. The deployed membership helper fixed recursion after the original SQL. |
| 0002 | 0002_recordings_upload.sql | Per-track uniqueness, upload state, key custody and integrity fields. Applied to empty recordings table per changelog. |
| 0003 | 0003_meeting_soft_delete.sql | UTC deleted_at and restrictive active_meetings_only SELECT policy. API also checks deletion. |
| 0004 | 0004_ai_worker_pipeline.sql | Nullable legacy recording target, meeting target, stage and lease fields, unique pipeline and sequence indexes, owner pipeline SELECT. Revision executes the shared SQL. Downgrade refuses to drop meeting-only jobs by restoring recording_id non-null first. |

On 18 December a read-only transaction found all nine expected tables with RLS, 13 public policies, two storage.objects policies, the configured private bucket, deleted_at, claim_token and both 0004 indexes. User FKs on profiles, workspaces, workspace_members, meetings and audit_events pointed to users. No `public.alembic_version` or installed `vector` extension was detected. Counts alone do not validate policy behavior. See [database notes](database.md) for the prior role checks.

**Migration warning.** [migrations/env.py](../Back-end/migrations/env.py) uses `core.config` and `core.models` imports with the backend root inserted, while current packages live under `app/core`. Its online path uses synchronous `engine_from_config` with INI settings despite the older async description. Verify imports, connection target, model metadata, policy differences and baseline in isolation. Compare the deployed schema and all four revisions before any authorized migration or stamping. Never replay the original dashboard SQL on the repaired project or apply overlapping DDL twice. Keep future model, Alembic, dashboard SQL, database notes and decisions aligned.

## 9. AI and machine learning pipeline

Read [worker operations](phase3.md) before changing [audio.py](../Back-end/app/workers/audio.py), [speech.py](../Back-end/app/workers/speech.py), [jobs.py](../Back-end/app/workers/jobs.py) or [celery_app.py](../Back-end/app/workers/celery_app.py).

### Capture, custody and upload

1. Rust creates an application-data `sessions/<uuid>/` directory with `meta.json`, `sys.bin`, `mic.bin` and a sensitive `key` file. Stop records end time, paused milliseconds and the `DONE` marker. Each stream stays on the capture worker. Timing excludes pause and uses cumulative interleaved PCM frames per track. The key is 32 bytes assembled from two UUIDv4 values. Review use of dedicated random key generation during hardening.
2. Each encrypted record starts with a little-endian u32 body length and u64 millisecond offset. The body contains a 12-byte nonce followed by AES-256-GCM ciphertext and tag. Nonce is big-endian u32 prefix (1 system, 2 mic) and u64 counter starting at 1. Legacy prefix 0 remains decodable. Previously recorded nonce reuse cannot be repaired retroactively. Header consistency is checked separately. GCM receives no additional authenticated header data.
3. Registration transmits the base64 raw session key inside the authenticated JSON request for each track. This requires transport protection outside loopback. [keywrap.py](../Back-end/app/core/keywrap.py) wraps it under a server-only 32-byte key with a random 12-byte nonce and stores base64 of nonce plus ciphertext and tag. Workers must have the matching wrapping key. This is server-decryptable media.
4. New object names use `{user_id}/{meeting_id}-{track}.bin`. Preserve legacy stored paths. [storage.py](../Back-end/app/core/storage.py) implements SigV4 with stdlib HMAC/hashlib, URL quoting and multipart XML. The client convention is 8 MiB parts. Default signed PUT expiry is 3,600 seconds. Native transport errors allow up to three total attempts with one- and two-second waits. HTTP failure responses return immediately. `upload_state.json` stores meeting ID, recording IDs, upload IDs, part counts and ETags. The API remints URLs. The desktop decides which parts to send. See section 7 for the reversed branch.
5. Completion checks upload ID, calls multipart completion and verifies HEAD Content-Length against size_bytes. This is the upload success gate. Full hash comparison occurs later during worker download. A verified track short-circuits subsequent plan requests. The meeting lock and unique index coordinate duplicate completion. After **every registered track** is uploaded, commit one queued pipeline job with meeting status Processing. Old uploads do not automatically backfill.

### Scheduling, inference and publication

| Stage | Actual behavior |
|---|---|
| Dispatch | Embedded beat schedules owlie.dispatch every 15 s with 30 s expiry. Database scan selects up to 32 eligible rows using FOR UPDATE SKIP LOCKED. Queued/retrying IDs are deferred 60 s for republication if unclaimed. Expired running jobs are eligible. Publish only IDs after transaction. |
| Preparing · 5% | Claim locks meeting then job, checks status, deletion, owner, backoff and lease. Increment attempts, issue fresh UUID claim token and three-minute lease. Renew every 30 s. Audit start. Late acknowledgments, rejection on worker loss and prefetch 1 reduce loss. |
| Media | Worker signs private GET and streams 256 KiB chunks with 60 s HTTP timeout. Enforce recorded size and SHA-256 before decoding. Reject invalid PCM16LE, rate, channels, prefix, counter, decreasing or inconsistent offsets, malformed body over 16 MiB, invalid tag, empty or unaligned frames and overlong tracks. Prefix 0 uses continuous frames despite legacy rounding. |
| Normalize | One or two raw tracks are decrypted in a private temporary directory. FFmpeg resamples each to 16 kHz mono, uses amix with longest duration and normalization, writes signed 16-bit WAV and checks the result. Defaults are 2 GiB per encrypted track, four hours of audio and 600 s FFmpeg timeout. |
| Transcribing · 30% | Lazy process-cached faster-whisper small multilingual, CPU INT8. Word timestamps and VAD enabled. Use segment fallback when words are absent, reject blank text or invalid ranges, clamp to audio bounds, return inferred language. Speaker retry loads saved ordered words instead. |
| Diarizing · 70% | Community-1 requires authorized HF access or a local model path. Scoped PyTorch safe globals allow Problem, Resolution and Specifications during checkpoint load. Use exclusive speaker turns in milliseconds. These indicate who spoke when, without identifying a person. Empty words bypass diarization. |
| Aligning · 90% | Sort words and turns. Choose greatest positive overlap. Equal best overlap across labels or no overlap leaves the word unassigned. Merge adjacent same-label words when gap is below 1,200 ms and combined span at most 15,000 ms. |
| Publish · 100% | In one transaction lock meeting then job and reject deleted, stale, expired or wrong-token results. Reuse speaker IDs by meeting and key to preserve display names. Create missing labels, replace that meeting's segments with zero-based sequence numbers, set language/status and audit. Atomic replacement changes segment IDs, so future citations need a stable anchoring strategy. |

**Failure paths.** Missing or failing diarization with words, including no turns, saves one unassigned row per word with `diarization_unavailable`. Meeting status becomes Completed while job status is partial. A speaker retry re-downloads and normalizes media but reuses words. Display job stage as well as meeting status. Failed retries should preserve readable text. With no words, completion can contain no segments.

Invalid recording data, bad tags, certain input errors and FFmpeg process failure map to `invalid_recording`. Transport errors, database operational failures, OS errors, subprocess timeouts, HTTP 408/429 and 5xx are retry candidates. Delay sequence is 30, 120 and 600 seconds, then terminal handling after attempt four. Other exceptions can become `processing_failed`. Exhausted lost-worker claims produce `worker_lost`. Manual retry allows failed/partial jobs only. Missing or deleted owners/meetings preclude valid publication. Handled exits clean temporary files. Recreate an unclean worker container to discard its writable layer while preserving the model volume. Database leases and tokens provide recovery even when Redis loses a message.

## 10. Security implementation

The following describes project controls and review findings, not a security certification.

| Boundary | Implemented | Remaining review |
|---|---|---|
| Consent | Explicit Start, optional default-on participant reminder, visible pause and stop, tray close protection | Test physical inputs, lock transitions, crash, quit during capture and prompt dismissal. No silent recording. |
| Identity | Supabase Auth email and browser Google PKCE S256. Native verifier, single-use code, fixed loopback listener, 180-second timeout and cancellation. React gets email only. | Desktop stores email and bearer token in app-data auth.json. Logout removes the file. Refresh, OS-backed storage and server-side invalidation need review. |
| JWT | HTTP bearer via get_current_user, JWKS cached 3,600 s, ES256 or RS256, issuer from Supabase Auth, authenticated audience and role, expiry and UUID subject | Exercise rotation, cache misses, malformed claims and provider outages. |
| Authorization | Owner predicates and soft-delete filters even when DB role can bypass RLS. Private recordings, active-meeting checks and signed GET/PUT. | Check membership on every future shared read, write, download, embedding and search. Signed GET can remain valid until expiry. |
| Data | AES-GCM local and stored audio, server key wrapping, upload size check, worker digest and tag checks | Local raw key near media, retained files, temporary PCM, backup and rotation procedure, tamper tests and retention policy. Transcript text is stored in database fields. |
| Audit | Title, deletion, upload completion, download authorization, retry, processing start and outcomes have audit paths | Review completeness, log access, retention and future edits. Soft deletion does not purge media. |
| Client and API | UUID parsing, allowed meeting resources, development CORS, dedicated S3 credential checks, settings validation hides input | Tauri CSP is null. Review IPC path scope for upload_session, API host override, HTTP exception strings and responses before release. Some upstream errors and native errors include raw details. |

**Handling rules.** Never print, copy, commit or include environment secrets, auth files, session keys, signed URLs, request bodies or personal meeting content in logs, tests or assistant prompts. Use synthetic fixtures. Keep the management credential outside application configuration and the worker. Use HTTPS outside local development. The desktop can send credentials to its configured API host, so validate that destination before use. Protect the wrapping key across deployments. Losing it can make existing recordings unreadable. Keep dedicated S3 credentials separate from Supabase API keys. Do not dump expanded Compose configuration.

## 11. Testing and validation

### Evidence ledger

| When and scope | Evidence | Limits |
|---|---|---|
| 8–9 Dec | UI and native builds, four session tests, 14 Python tests and one .NET test recorded | .NET sanity assertion is always true. No real device guarantee. |
| 17 Dec Phase 2 | Initial offline runs of 18 then 19 Python tests. Final 22 passed with four warnings and 13/13 live checks in changelog | Earlier REST 403 and missing PATCH/DELETE were resolved in that environment. The Python harness bypasses Rust part selection. |
| 17 Dec Phase 3 | Full Python suite then 35 passed with four warnings. Six Rust tests and .NET and UI builds recorded. Later Python suite reached 37 then 39 passes with two skips offline. | Historical counts reflect different snapshots. Do not add totals. |
| 17 Dec desktop | Nine native tests after OAuth, then 11 after two close-rule checks, plus native build. Google login, meeting area and intentional logout confirmed by user. | No final interactive tray matrix or physical capture proof. |
| 18 Dec earlier in this conversation | Offline Python suite first reported 6 failures, 33 passes and 2 skips with temporary filesystem permission errors. Outside that restriction pytest exit 0, **39 passed, 2 skipped, 2 warnings**. | Two opt-in PostgreSQL tests skipped. Live connectivity test excluded. Warning details unavailable. No source change was needed. |
| Handover review | Tracker recount, source and manifest review, Git and hardware checks, read-only Supabase metadata in section 8 | No new builds, interactive sign-in, recording, mutation, model run or full benchmark. No previous raw benchmark trace was supplied. |

### Test map

- `Back-end/tests/conftest.py` provides shared test setup. `test_phase2.py` exercises key wrapping, wrong sizes, signing structure and determinism, unsafe S3 credentials, registration and owner scope, plans, size failures, multipart XML, title, soft delete and download. `test_google_oauth.py` exercises validation and mocked PKCE responses. `test_health.py` checks startup without a database.
- `test_pipeline.py` covers Rust bytes and legacy decoding, alignment, two-track queueing, private routes and simulated worker cleanup/failures. `test_speech_fixture.py` checks independent reference timing and gaps. Neither replaces model evaluation.
- `test_meeting_postgres.py` and `test_jobs_postgres.py` opt into transaction-scoped writes and rollback. They cover lifecycle, queue claims, lost delivery, lease and stale publication, partial results and preservation of renamed speakers. `test_supabase.py` probes REST connectivity using a missing table response and can print a project address. Redact output.
- Rust inline tests cover nonce separation/stereo timing, Python decoder fixture, chunk round trip, truncation, pause, interruption, callback parsing, PKCE vector, synthetic callback, idle and active close rules. No native multipart regression test was found. No automated React interaction suite was evident in the frontend scripts.
- Historical live integration included API startup, SQL reads and rollback, two-user login, profile/workspace REST isolation, CRUD, denied foreign access, private object round trips, signed multipart and authorized GET. Earlier anonymous, foreign and deleted cases yielded 401, 403 and 404. Disposable fixtures were reported removed.
- Historical speech testing used synthetic English and a silent second track. Duplicate completes yielded one job. Missing HF access preserved 19 timestamped words and four keywords. A second account got 403 on all four review routes. Redis restart tested idle recovery. A forced worker stop with accelerated lease expiry produced 19 distinct rows on the second attempt. A separate real-model test used local encrypted input and disposable PostgreSQL 17 in place of live object download. No single recorded test establishes every hop from actual Windows capture to authorized labeled playback.

**Missing coverage.** Prioritize fresh and resumed native PUT requests, crash windows and disk errors, independent mic and system content, long or silent tracks, natural lease expiry under load, repeated identity switches, stale signed links, speaker renaming, seeking, complete role isolation and synthetic acoustic variety. Verify long meeting latency end to end and release packaging. Do not infer production quality from fixture results.

## 12. Current Phase 3 status and performance

**Independently counted 17/18 checked (94.4%).** The first eight infrastructure tasks and nine of ten speech/persistence tasks are checked. The remaining row is P3.18. No task status changed. The earlier 94% statement is correct under equal checkbox weighting.

| Reported detail | Verification and interpretation |
|---|---|
| Intel Core i5-1335U | Changelog identifies it. Windows reported the same 13th-generation CPU, 10 cores and 12 logical processors, about 16 GB installed memory and Intel Iris Xe graphics. Docker resource limits during the historical run are unknown. |
| Small INT8 on CPU | Matches settings, Compose defaults, local configuration checks and changelog. Caches use process-level lru_cache and a persistent volume. |
| Pyannote Community-1 | Matches default and recorded short runs. It never started during the timed-out long repeat. The current container was not probed for weights. |
| 30-minute target | PRD requires a speaker-labeled timestamped transcript within 300 seconds after upload. 1,800 seconds of media divided by 300 requires at least 6× real-time throughput, a total real-time factor ≤0.167. |
| Latest failure | Changelog and tracker record **301.9 seconds during Whisper**, incomplete transcription, no diarization or persistence. Evaluator arms a 300-second alarm. Native work can return control late. The number is a cutoff, not a completed runtime or a 1.9-second optimization gap. |

### How to interpret the experiments

[PowerShell generator](../Back-end/tools/evaluate-speech.ps1) uses Windows David and Zira Desktop voices for four alternating English turns. It streams JSON-encoded synthetic WAVs into a separate worker-container process with offline model access and four OpenMP threads. [Python evaluator](../Back-end/tools/evaluate_speech.py) expects 22,050 Hz mono PCM16, inserts half-second gaps, and for the long check repeats and trims to exactly 1,800 seconds. FFmpeg converts to 16 kHz **before** timing. Timed work includes model initialization, transcription, diarization and alignment. It excludes synthesis, transfer, job dispatch, download, decryption, normalization and database publication. It does not score WER or DER on the long run.

| Recorded experiment | Result | Interpretation |
|---|---|---|
| First CPU long attempt | At 322 s elapsed the audio timestamp reached 115 s. Peak process RSS about 2.26 GiB. | Partial ASR only. That observed pace is about 0.36× real time. Do not extrapolate a precise finish time or combine this with the later timeout. |
| Isolated worker with real models | 23.55 s input completed in 102.9 s on attempt one with four A-B-A-B segments | Included real decryption, normalization, models and persistence. Local encrypted input substituted for remote download. |
| Short scoring run | 23.553 s input, 62.04 s on reported second run, two speakers, 4/4 correctly mapped turns, 0/51 word edits. Pyannote pooling warning. | Clean non-overlapping English. Different scope from the 102.9 s test. |
| Diarization error | 25.77% full-clip DER, 5.5549 s missed. Estimated speech-activity DER 4.08%, 0.6234 s false alarm and 0.0044 s missed. Zero speaker confusion reported. | Full clips include synthesizer pauses. The alternative uses an independent activity heuristic. Neither is human annotation. |
| Repeat long attempt | 301.9 s timeout in transcription | Deadline failed even before including subsequent stages. Raw trace, finished long ASR time and long diarization time are unavailable. |

**Scoring contract.** WER uses token edit distance over lowercase English letters and digits. DER uses zero collar and includes overlap in the metric. The activity estimate uses 20 ms frames above −50 dBFS RMS and bridges gaps shorter than 250 ms. The test maps anonymous speakers globally and checks the longest-overlapping segment for each reference turn. The script requires two labels and all four correct turns. It reports WER and DER without enforcing a numeric production threshold. Preserve this reference and report both DER values. The project specifies no broader accuracy SLA. Agree on acceptable tradeoffs before reducing model quality.

**Feasibility judgment.** The current measured CPU configuration is not a credible five-minute solution for this fixture. The only demonstrated long-run bottleneck is ASR. Long diarization cost remains unknown. There is no evidence that minor tuning alone will reach the goal. Hardware acceleration is plausible but unverified. More concurrent jobs can improve throughput across meetings without shortening a single meeting.

**Already in place** are CPU quantization, small multilingual weights, VAD, lazy caches, offline reuse, four OpenMP threads in the evaluator, background inference and avoiding repeated ASR during a partial retry. No documented comparative GPU, batch, beam, smaller-model or optimized-runtime experiment was found.

**Proposed evaluation sequence, not performed here**

1. Reproduce baseline on an idle worker. Record container CPU/memory limits, host power mode, versions, warm and cold load, stage times, queue delay, speech density and peak memory. Retain the 300-second pass/fail test. A separately measured completion run can quantify the deficit.
2. Compare one variable at a time, including thread count, decoding options, batched inference or smaller multilingual models. Preserve timestamp alignment. Evaluate quality on identical synthetic fixtures plus more speakers, silence, background noise and overlapping turns.
3. Measure diarization separately and jointly. Assess a CUDA-compatible worker if CPU results remain insufficient. Keep model or hardware changes reversible. Never skip diarization to mark the deadline passed.
4. For full acceptance, use a permitted synthetic two-track upload with an authorized owner. Start the post-upload clock when the final verified completion commits. Include dispatch, private download, validation, normalization, both models, alignment, persistence and owner-readable labeled results. Record upload duration separately. Confirm completed job at 100%, distinct ordered segments, matched speakers and no duplicate output. A partial meeting or inference-only pass cannot close P3.18.

## 13. Technical decisions and development history

The dated [decision log](decisions.md) and [changelog](changelog.md) carry the historical rationale. Later decisions supersede earlier implementation notes.

| Date | Choice or problem | Rationale, alternatives and resolution |
|---|---|---|
| 7 Dec | Windows-first local capture | No meeting platform API or bot dependency. Explicit confirmation protects consent. Post-session processing avoided streaming orchestration. Do not revive PCare, WPF or EF Core assumptions. |
| 7 Dec | Tauri, Rust and React | Native device access and a lighter shell than Electron. WPF and WinForms limited planned UI reuse. A single native worker owns non-Send streams. |
| 7 Dec | FastAPI, Supabase, Celery and Redis | Avoid premature microservices and self-hosted identity. PostgreSQL supports relational controls. Long jobs need retries and recovery beyond in-request tasks. Node would complicate Python model integration. |
| 7 Dec | Local faster-whisper and pyannote | Control cost and data flow, support local inference, avoid paid hosted ASR/diarization. Anonymous labels are editable metadata in the design. |
| 8 Dec | User JWTs, Alembic, reorganized folders | Per-user isolation replaces any shared credential model. SQLAlchemy models drive migration work. Dashboard SQL remains necessary for Supabase-specific controls. Avoid the parallel old service tree. |
| 9 Dec | Multipart, wrapped keys, separate tracks | Whole-file retries are expensive. Avoid routing media through FastAPI. Server decryption enables processing. Separate track rates and upload IDs require distinct rows. Minimal login arrived early for testing. |
| 17 Dec | Authentication and live access errors | Historical HTTP 544 cleared. JWT checks gained ES256, issuer and audience validation. Timezone and DB session cleanup corrected. REST 403 findings were followed by successful retests without additional persistent grants. No proven single cause for every incident. |
| 17 Dec | Storage path and signing repairs | Earlier service-role guidance is superseded. Credentials in the access ID could leak. Use generated S3 keys only. Fix multipart XML and two-component paths. Use explicit response track instead of inferring from filenames. Null object owner required an authorized signed GET. |
| 17 Dec | PATCH/DELETE returned 405 | Owner-only title edits and soft deletion added with audit and active-record filtering. Historical retest passed. |
| 17 Dec | Encryption timing and jobs | Distinct nonce namespaces prevent cross-track collisions. Cumulative frame positions avoid rounded drift. One durable meeting job waits for all tracks and tolerates duplicate delivery. Preserve partial words. |
| 17 Dec | PyTorch checkpoint restriction | Scoped allowlist for three pyannote descriptors solved model loading. Avoid global unsafe pickle settings. Gated download and offline cache load were validated. |
| 17 Dec | OAuth and window behavior | Browser PKCE avoids embedded Google sign-in and client secrets. Exact loopback callback avoids custom protocol registration. Hiding existing windows preserves navigation and visible controls. |
| 17 Dec | Synthetic scoring | Report both clip and independent activity DER to expose silence effects rather than defining truth from model output. |

**Constraints for future changes.** Keep business logic out of React. Reuse existing modules, platform features and dependencies before adding abstractions. Follow Ponytail and document deliberate shortcuts with its prescribed comment. Use synthetic data. Preserve recovery files, legacy chunk decoding, waveform timing, idempotent completion, same-meeting speaker references, ownership checks, UTC records, soft deletion and audits. No speculative schema or dependency changes. Update tracker, changelog and dated decisions for actual implementation work only after required evidence. The present documentation task leaves them untouched.

## 14. Deployment and infrastructure

### Implemented local arrangement

Windows runs the Tauri host, Vite during development and a separately started FastAPI process. Docker Desktop in Linux mode runs [compose.yaml](../Back-end/compose.yaml) project `owlie` with only Redis and worker. Supabase provides remote Auth, private Storage and PostgreSQL in ap-northeast-1. There is no Compose database, API, frontend, Ollama or GPU service. No production deployment, CI release pipeline or AWS provisioning record was located.

- Redis 7 Alpine has no host port. Health uses redis-cli ping every 5 s with 3 s timeout and 10 retries. Worker startup depends on healthy Redis. Both restart unless stopped.
- [Dockerfile.worker](../Back-end/Dockerfile.worker) installs API requirements and CPU inference libraries, creates a non-root worker, copies app sources and uses a named models volume mounted at `/models`. HF_HOME points under that mount. Hugging Face telemetry and pyannote metrics collection are disabled by image settings. The Docker build context allowlist excludes .env.
- Celery starts with embedded beat, schedule file under /tmp, INFO logging, one inference slot by default and a targeted ping health check every 60 s. Run only one scheduler. Separate beat before replicating workers. Model caches are process-local as well as disk-backed. Worker code is copied into the image and needs rebuilding after edits.

### Environment inventory

See [settings](../Back-end/app/core/config.py), [template](../Back-end/.env.example) and Compose. Only names and nonsecret defaults are described. The backend loads `Back-end/.env` from its working directory and caches settings. A running container may differ from files.

| Names | Purpose and scope |
|---|---|
| SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, SUPABASE_JWKS_URL | Project base, public Auth client and JWT validation keys endpoint. Use matching project settings. |
| SUPABASE_SECRET_KEY, SUPABASE_SERVICE_ROLE_KEY | Privileged server-only settings when needed. Never use for S3 signing or ship to desktop. The latter is recognized in code even where omitted from template. |
| SUPABASE_ACCESS_TOKEN | Management CLI only. Keep outside application settings and containers. Pydantic ignores unrelated environment entries. |
| DATABASE_URL | PostgreSQL connection shared by API and worker. Use compatible driver settings and protected transport. |
| STORAGE_BUCKET, S3_REGION | Private bucket defaults to recordings. Region defaults to ap-northeast-1. |
| S3_ACCESS_KEY_ID, S3_SECRET_ACCESS_KEY | Generated dedicated S3 pair for server and worker. |
| KEY_ENCRYPTION_KEY | Stable server wrap key, 32 bytes encoded as 64 hex characters or base64. Same custody across API and worker. |
| REDIS_URL | Broker address. Compose overrides it with the internal redis service on port 6379 database 0. The host API does not need a published broker port for the durable job path. |
| HF_TOKEN, DIARIZATION_MODEL | Gated read access and Community-1 repository or accessible mounted local path. Do not assume cached files bypass the code's token/path guard. |
| WHISPER_MODEL, WHISPER_DEVICE, WHISPER_COMPUTE_TYPE | Defaults small, cpu and int8. Worker also moves diarization to CUDA when device is cuda and a compatible runtime exists. |
| MODEL_CACHE_DIR, HF_HOME | Settings default /models. Image uses /models/hf for Hub. Compose does not explicitly pass MODEL_CACHE_DIR overrides. |
| WORKER_CONCURRENCY | Compose startup option, default 1. |
| MAX_AUDIO_SECONDS, MAX_TRACK_BYTES, FFMPEG_TIMEOUT | Defaults 14,400 seconds, 2,147,483,648 bytes per track and 600 seconds. |
| LLM_PROVIDER, OLLAMA_BASE_URL | Reserved for planned language service. No active generation path found. |
| GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REDIRECT_URI, GOOGLE_PROJECT_ID | Provider and future integration settings. Desktop Google login uses Supabase-managed credentials. No Calendar grant established. |
| OWLIE_TEST_POSTGRES | Test-only opt-in for database rollback suites. |
| HF_HUB_OFFLINE, OMP_NUM_THREADS, PYTHONPATH | Evaluator process uses offline mode, four OpenMP threads and /service module root. |
| TAURI_DEV_HOST | Optional Vite host/HMR override. Desktop API address is separately read from app-data settings.json field api_base. |

### Proposed deployment options and sizing

These are engineering estimates for investigation. No cloud resources, GPU runtime, infrastructure templates, cost estimates or production capacity guarantees exist in this review.

- **Baseline.** Current machine has approximately 16 GB RAM and integrated Intel graphics. It can run the recorded short CPU workflow. It has no observed NVIDIA CUDA device. A supported Windows output routing source and mic are necessary for a distinct dual-track test. Model download requires network, licensing access and persistent disk. No minimum CPU, RAM or VRAM specification has been proven.
- **Sizing method.** At 48 kHz, 16-bit, mono per track, 1,800 seconds takes 172.8 MB per raw track. Two tracks require 345.6 MB plus encryption overhead. A 16 kHz mono mix adds 57.6 MB. Budget additional space for temporary ciphertext, retained sessions, cached weights and concurrent jobs. At maximum inputs reserve multiple GiB of scratch per job and measure actual peaks. The 2.26 GiB historical ASR RSS excludes a validated full worker peak.
- **Candidate pilot.** Start evaluation with one API process, one private broker, one scheduler and one inference slot. A trial CPU worker allocation of 4–8 vCPUs and 8–16 GiB RAM is a measurement starting point only. Benchmark sustained throughput and memory before scaling. Derive concurrent slots from incoming meeting rate times measured service duration, allowing headroom for bursts.
- **AWS option.** Keep existing Supabase services and evaluate a nearby private compute deployment subject to data-location requirements. A containerized API behind HTTPS, private Redis-compatible broker, separate beat and EC2-based inference worker with protected scratch/model volumes are possible. Use managed secrets and restricted network access. Actual API container packaging, IAM, monitoring, backups and rollout procedures remain design work. Supabase S3 compatibility does not establish an AWS S3 deployment.
- **GPU option.** Evaluate an NVIDIA-equipped worker with matching driver/container support, CUDA-capable PyTorch, torchaudio and faster-whisper runtime libraries. The current image pins CPU wheels. Changing a device variable alone is insufficient. Compare supported precision modes, both model stages, memory, cold start, fixture quality and full owner-visible latency before selecting an instance. Keep a CPU fallback for functional tests.

## 15. Remaining development roadmap

These are proposed work boundaries based on the tracker. They do not authorize changes or create new completed tasks.

| Sequence | Depends on | Acceptance evidence and risk mitigation |
|---|---|---|
| Protect the snapshot and qualify the desktop path | Current untracked source | Separately review a safe baseline excluding secrets, sessions, generated files and local CLI state. Test native ETag decisions and distinct system/mic content with synthetic data. Preserve recovery on failed upload. |
| Resolve P3.18 | Stable audio fixture and worker, verified upload for end-to-end acceptance | Reproduce, measure, compare and run the post-upload test from section 12. Quality must remain visible. Do not substitute a shorter clip or partial job. |
| Complete Phase 4 core review | Existing owner endpoints and real account data | Live tray and off-screen checks, empty/failed/partial/complete history, transcript navigation, speaker edits with audit and preserved names. Establish an authorized decryption/playback design before seeking. A signed encrypted .bin is not playable audio. |
| Implement Phase 5 and finish Phase 4 intelligence | Ordered evidence, stable timestamp anchors, reviewed migration baseline | Generate summaries and editable tasks. Add retrieval with scoped embeddings and citations, answers that can decline unsupported claims and click-through to timestamps. Keep Calendar consent independent and avoid automatic recording. |
| Phase 6 collaboration | Membership policy and scoped retrieval | Role matrix, invitations or membership lifecycle as later specified, revocation, workspace library and cross-meeting search. Include deletion and negative access tests for derived data. |
| Phase 6 release | Verified security, reliability, latency and Windows packaging | Resolve token and key storage, transport, retention, error redaction, worker observability, restore drills and large-file handling. Validate installer, upgrade and rollback on Windows 10/11. Run a controlled beta only after authorization. |

Cross-cutting risks include duplicate publication, incomplete uploads mistaken for success, loss of wrapping keys, sample leakage, spoofed meeting detection, expired tokens, stale vector results, and real-world speech variation. Preserve locked publication, fail closed on authorization, keep recoverable data, filter retrieval before generation and use measured quality gates. A browser workspace is in the PRD but lacks a separate build plan. Analytics beyond the supplied design and multilingual guarantees remain unspecified.

## 16. Project setup and execution

These PowerShell instructions are for a future authorized development session. They were not executed as deployment steps during documentation. Use separate terminals starting from the repository root. Reuse a working environment. Never overwrite an existing .env or initialize a second project over this one.

### 1 · Check tools and install dependencies

Use Windows 10/11, Python 3.11+, Node/npm, Rust with Windows build tools and WebView2, Docker Desktop with Linux containers, and .NET 8 for the scaffold. On the reviewed machine Rust and .NET were available by full path even when absent from the shell PATH. Use a terminal configured for those tools.

```powershell
node --version
npm.cmd --version
python --version
cargo --version
dotnet --list-sdks
docker compose version
Set-Location Front-end
npm.cmd ci
```

In a separate root terminal, use the backend manifest directly. The following avoids relying on automatic package discovery across multiple backend subdirectories. Run installation only when preparing a development environment.

```powershell
Set-Location Back-end
if (-not (Test-Path .\.venv\Scripts\python.exe)) { python -m venv .venv }
$python = '.\.venv\Scripts\python.exe'
$deps = & $python -c "import pathlib,tomllib; p=tomllib.loads(pathlib.Path('pyproject.toml').read_text(encoding='utf-8'))['project']; print(*p['dependencies'],*p['optional-dependencies']['dev'],sep='\n')"
& $python -m pip install $deps
```

The worker image installs its own pinned speech packages. Do not mix the CPU wheel list into the host API environment without a specific reason.

### 2 · Configure existing services

From Back-end, create a template copy **only on a fresh setup**. Enter values through a private editor or approved secret store using the inventory in section 14. Never post the file in chat.

```powershell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
git check-ignore .env
```

Use the existing managed Supabase project. There is no local PostgreSQL service to start here. Confirm availability via a read-only metadata check and verify the database, Auth, JWKS URL, private bucket and S3 credentials belong to the intended environment. Do not automatically migrate, stamp or seed it. A fresh independent database needs a separate reconciliation plan for RLS, Auth references and schema history.

For browser login preserve the Supabase additional redirect `http://127.0.0.1:43821/auth/callback`. Google redirects to the Supabase Auth provider callback `https://<project-ref>.supabase.co/auth/v1/callback`. Keep the site URL unchanged. For model setup accept [Community-1 access conditions](https://huggingface.co/pyannote/speaker-diarization-community-1) with the authorized account and supply a read token privately.

### 3 · Start Redis and Celery

From Back-end, ensure the target is appropriate. Starting a worker can process existing eligible jobs. Use an isolated test target for synthetic exercises.

```powershell
docker compose up -d redis
docker compose exec -T redis redis-cli ping
docker compose up -d --build worker
docker compose ps
docker compose exec -T worker celery -A app.workers.celery_app:app inspect ping
```

Expect PONG and a worker reply. Alternatively `docker compose up -d --build` starts both. No separate beat command is needed. Initial model loading can require downloads. With access configured, these commands initialize caches and then check offline speaker load.

```powershell
docker compose exec -T worker python -c "from app.workers.speech import whisper,speaker_model; print(type(whisper()).__name__,type(speaker_model()).__name__)"
docker compose exec -T -e HF_HUB_OFFLINE=1 worker python -c "from app.workers.speech import speaker_model; print(type(speaker_model()).__name__)"
```

### 4 · Start API and desktop

From Back-end use the virtual environment. Source defaults to port 8000. The 17 December changelog records an app-data override to 8001 because an older process occupied 8000. Confirm the actual local api_base before selecting one port. Avoid sending credentials to an unknown process.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

From another terminal adjust the probe port to match. Use the frontend directory for desktop scripts.

```powershell
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/v1/health'
Set-Location Front-end
npm.cmd run tauri dev
```

The Tauri command starts Vite. `npm.cmd run dev` alone starts the UI server without native IPC. Open the dashboard from the bar or tray. Closing the dashboard normally hides it. Quit from the tray to exit.

### 5 · Verify code and integration

From the repository root, run the appropriate checks for the affected layers. Ensure the opt-in PostgreSQL test flag is absent for an offline run.

```powershell
dotnet build Owlie.sln
dotnet test Owlie.sln
Push-Location Front-end
npm.cmd run build
Set-Location src-tauri
cargo check
cargo test --lib
cargo build
Pop-Location
Push-Location Back-end
.\.venv\Scripts\python.exe -m pytest --ignore=tests/test_supabase.py
Pop-Location
```

From Back-end, `.\.venv\Scripts\python.exe -m pytest` adds the live connectivity probe. For **authorized isolated database testing only**, set `$env:OWLIE_TEST_POSTGRES='1'` in a dedicated test terminal and run the full suite. The extra tests perform writes inside rollback transactions. Close that terminal afterwards. Never run `_live_integration.py` as routine verification. It creates and deletes remote users and objects and requires explicit approval for the target.

### 6 · Run AI benchmarks

Use Windows PowerShell with Microsoft David Desktop and Microsoft Zira Desktop installed. From Back-end, with warm disk caches and an idle worker, run each command separately. The scripts copy the evaluator into the container and use synthetic audio only. No meeting or storage object is created by the evaluator.

```powershell
powershell.exe -NoProfile -File tools/evaluate-speech.ps1
powershell.exe -NoProfile -File tools/evaluate-speech.ps1 -Long
```

Record language, stage durations, speaker turns, WER and DER from the short run. The long run tests inference timing with nonempty outputs. See section 12 before interpreting a pass.

### Troubleshooting

| Symptom | First diagnostic |
|---|---|
| API healthy but dashboard fails | Verify effective API port, current login, matching JWKS issuer and database configuration. Health is static. Check for old server process if PATCH returns 405. |
| Google callback times out | Check listener port 43821, exact redirect, browser completion within 180 s and cancellation state. Never log the code. |
| Both tracks sound identical or start fails | Check input names, Stereo Mix availability, I16 support and selected devices. Isolate synthetic sources. |
| Progress advances but upload fails | Inspect native missing-part condition and persisted state handling without printing keys or URLs. Preserve files. Check S3 region, dedicated pair, upload ID and HEAD size. |
| Job stuck queued | Verify all tracks uploaded, committed pipeline row, Redis ping, exactly one beat, worker ping, next_attempt_at and lease. Do not manually expire production leases. |
| Completed meeting lacks speakers | Inspect job stage and error code. Verify HF gate, cache, model path and scoped checkpoint loader. Retry only eligible jobs via authorized API. |
| Offline model load fails | Confirm initial download, persistent volume and configured token or mounted path. A recreated container must retain model storage. |
| Test permissions fail | Confirm writable temporary directory and normal user context. Distinguish filesystem failures from speech quality or model failures. |
| Migration import or duplicate DDL error | Stop before writes. Read section 8 and compare target catalog, Python import paths, INI and existing SQL history. |

## 17. Current project summary

| Phase | Checked | Open | Tracker percentage |
|---|---:|---:|---:|
| 0 Foundation | 5/5 | 0 | 100% |
| 1 Desktop capture | 4/4 | 0 | 100% |
| 2 Backend | 20/20 | 0 | 100% |
| 3 AI workers | 17/18 | 1 | 94.4% |
| 4 Review UI | 2/9 | 7 | 22.2% |
| 5 Intelligence | 0/5 | 5 | 0% |
| 6 Workspace and release | 0/7 | 7 | 0% |
| **Total** | **48/68** | **20** | **70.6% of rows** |

The project has a desktop shell, capture and transfer code, verified backend foundations, functional synthetic speech processing and a partial review surface. It is pre-release. Unweighted tracker coverage overrepresents granular verification tasks relative to broad future features. Major risks are unverified desktop media delivery, CPU latency, retention and migration drift, secure playback, incomplete intelligence and release safeguards.

**Recommended next five steps for a separately authorized development session**

1. Preserve the untracked snapshot safely. Immediately reproduce fresh/resumed Rust part selection with a synthetic test before relying on desktop uploads.
2. Verify distinct audio, pause timing, restart behavior and native upload through both tracks. Document retention and test window restoration.
3. Profile Phase 3, compare quality-preserving configurations and verify the full five-minute owner-visible result.
4. Finish Phase 4 history, processing recovery, secure playback, seeking and speaker names. Reconcile migration state before any schema change.
5. Build Phase 5 evidence-linked features, then Phase 6 role isolation, operational safeguards, installer and controlled pilot.

## 18. AI assistant handover context

For a standalone prompt use [PROJECT_CONTEXT_SUMMARY.md](PROJECT_CONTEXT_SUMMARY.md). The following compact version is sufficient to orient a session with repository access.

> Continue Owlie.ai, a Windows consent-first meeting companion. Read AGENTS.md, plans/task.md, docs/ponytail.md and the relevant PRD, architecture, UI, database, decisions, changelog and phase3 notes. Preserve all untracked work. No Git commits existed at the 18 Dec 2026 snapshot. Use Front-end for React/Tauri, Front-end/src-tauri/src for native capture, and Back-end/app for FastAPI and Celery. Ignore Owlie.Service and legacy medical examples. Supabase Tokyo is managed and private. Use read-only checks unless mutations are specifically authorized. Never expose credentials or real recordings.
>
> Phases 0–2 are marked complete. Review the reversed ETag condition in upload.rs before trusting native PUTs. Check the default-input loopback fallback and retained local sessions. Phase 3 is 17/18. Whisper small CPU INT8 timed out at 301.9 seconds before Community-1 on a 30-minute synthetic fixture. Require a complete speaker-labeled result within five minutes after upload. Phase 4 is 2/9 with real reads and search but pending live tray checks, playback, renaming and actual AI content. Phases 5–6 remain open. Preserve explicit Start, visible controls, pause exclusion, recovery markers, separate track nonces, wrapped keys, owner checks, soft deletion, audits and stale-worker rejection. Never replay migrations blindly. Follow the user's current scope and keep historical evidence distinct from live verification.
