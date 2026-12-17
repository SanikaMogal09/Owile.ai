# Owlie.ai

**A Windows desktop companion for live meeting captions and post-meeting review.**

Owlie.ai captures microphone and system audio from your PC during calls on Zoom, Microsoft Teams, Google Meet, and other meeting apps. You start recording from a floating control bar. An optional local assistant shows draft captions and highlights during the call. Afterward, a separate speech pipeline creates a timestamped transcript you can search and review.

**Development preview** · Windows 10/11 · Tauri 2 · React 19 · FastAPI · Supabase

[Quick start](#quick-start) · [How it works](#how-it-works) · [Testing](#testing) · [Roadmap](#roadmap) · [Documentation](#documentation)

> [!IMPORTANT]
> Record only with authorization and participant consent. System audio can include sounds from other applications. Recording requires an explicit **Start** action. Owlie does not join calls as a meeting bot.

## What works today

| Area | Current capabilities |
| --- | --- |
| Recording | Floating controls, elapsed time, pause, resume, stop, device selection, separate encrypted audio tracks, and interrupted-session detection |
| Live AI | Opt-in captions, provisional speaker labels, recent highlights, possible decisions and actions, and timestamped excerpts in response to questions |
| Accounts and uploads | Email and Google sign-in, private recording storage, resumable multipart uploads, and owner-scoped access |
| Post-meeting processing | Transcription, speaker diarization, timestamp alignment, background retries, and readable partial results when speaker labeling fails |
| Review | Signed-in meeting history, processing status, transcript search, speaker labels, and text export |

Live summaries and answers use excerpts from the conversation. Action and decision suggestions use English cue phrases. The signed-out dashboard contains labeled examples. Generated summaries, editable tasks, audio playback, and conversational Q&A are still in development.

## How it works

```mermaid
flowchart TD
    A[User presses Start] --> B[Windows system audio and microphone]
    B --> C[Encrypted local recording]
    B -->|Optional live preview| D[Local Docker container]
    D --> E[Draft captions, speaker labels and excerpts]
    C -->|Stop| F[FastAPI registration and signed upload]
    F --> G[Private Supabase Storage]
    F -->|All tracks verified| H[PostgreSQL processing job]
    H --> I[Redis and Celery]
    G --> J[Decrypt and normalize with FFmpeg]
    I --> J
    J --> K[Transcribe and assign speaker turns]
    K --> L[PostgreSQL transcript and speakers]
    L -->|Owner-authorized API| M[Desktop review]
```

| | During the meeting | After the meeting |
| --- | --- | --- |
| Speech recognition | Faster-Whisper Tiny, CPU INT8 | Faster-Whisper Small, CPU INT8 |
| Speaker labels | Microphone source and provisional remote voice clusters using Community-1 embeddings | Pyannote Community-1 diarization aligned with timestamped words |
| Output | Temporary captions and MiniLM-ranked excerpts | Saved transcript, speakers, and processing status |
| Lifecycle | Network-disabled local container, one per opted-in session | Durable background job after all registered tracks upload |

### Privacy and storage

- The desktop encrypts audio chunks with AES-256-GCM. The API wraps the session key so authorized workers can decrypt recordings for processing.
- Live notes clear when you stop. The desktop retains encrypted local recordings after upload in the current preview.
- The development setup uses hosted Supabase Auth, PostgreSQL, and private Storage. Local inference still requires network access for account services, uploads, and saved meeting review.
- Keep environment files, session keys, local account files, and signed URLs private. Use HTTPS outside local development.

## Quick start

These instructions use **Windows PowerShell**. Start each terminal at the repository root. The desktop scripts live in `Front-end`.

### 1. Install prerequisites

- Windows 10 or 11 with a microphone and playback device
- Node.js and npm compatible with Vite 8
- Rust and Cargo with the MSVC toolchain, Visual Studio C++ Build Tools, and WebView2
- Python 3.11 or newer
- Docker Desktop running Linux containers with Docker Compose
- A configured Supabase development project with Auth, PostgreSQL, and a private recordings bucket

The optional .NET 8 solution contains scaffolding and is separate from the desktop and API runtime.

### 2. Configure the backend

```powershell
Set-Location Back-end
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Fill in `Back-end/.env` privately using the [environment template](Back-end/.env.example).

| Settings | Purpose |
| --- | --- |
| `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_JWKS_URL` | Authentication and token validation |
| `DATABASE_URL` | PostgreSQL connection for the API and workers |
| `STORAGE_BUCKET`, `S3_REGION` | Private bucket and project region. The existing project uses Tokyo, `ap-northeast-1`. |
| `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | Dedicated Supabase Storage S3 credentials for server-side signing. Never substitute API keys. |
| `KEY_ENCRYPTION_KEY` | Stable 32-byte wrapping key shared by the API and workers. Protect it so existing recordings remain readable. |
| `HF_TOKEN` | Hugging Face read token after accepting the [Community-1 access conditions](https://huggingface.co/pyannote/speaker-diarization-community-1) |

For Google sign-in, enable the provider in Supabase and allow the exact desktop redirect `http://127.0.0.1:43821/auth/callback`. See [desktop Google sign-in](docs/architecture.md#desktop-google-sign-in).

> [!WARNING]
> The API expects a provisioned schema through revision `0004`. Docker Compose starts Redis and the worker only. Review the [database setup and migration history](docs/database.md) before applying any SQL. The original dashboard script predates policy repairs. Avoid replaying it or applying overlapping Alembic and dashboard migrations.

### 3. Install Python dependencies and start the services

Continue in `Back-end`. The commands read the API and test dependencies from [pyproject.toml](Back-end/pyproject.toml). Docker installs the speech dependencies separately.

```powershell
python -m venv .venv
$python = '.\.venv\Scripts\python.exe'
$deps = & $python -c "import pathlib,tomllib; p=tomllib.loads(pathlib.Path('pyproject.toml').read_text(encoding='utf-8'))['project']; print(*p['dependencies'],*p['optional-dependencies']['dev'],sep='\n')"
& $python -m pip install $deps

docker compose up -d --build
docker compose ps
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Check [API health](http://127.0.0.1:8000/api/v1/health) or open the [interactive API documentation](http://127.0.0.1:8000/docs). If the desktop has an `api_base` override in its app-data `settings.json`, use the matching port.

### 4. Launch the desktop

In a second terminal, run the following commands.

```powershell
Set-Location Front-end
npm.cmd ci
npm.cmd run tauri dev
```

The floating bar appears first. Open the dashboard with the arrow or choose **Open Owlie.ai** from the tray. Closing the dashboard hides it. Choose **Quit** from the tray to exit.

### 5. Enable Live AI (optional)

Follow the [Live AI setup guide](docs/live-ai.md#local-installation) to cache the extra models and build the `owlie-live:local` image. The preview expects Docker Desktop's `desktop-linux` context and the `owlie_models` volume.

Sign in, open **Live AI**, and enable **Use local AI for future recordings**. Once everyone has agreed, press **Start** and confirm the reminder. The first preview takes time while the local models load.

## Testing

Run these checks from the repository root with dependencies installed. Leave `OWLIE_TEST_POSTGRES` unset for offline backend testing.

```powershell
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

With the live image, model cache, and Windows David and Zira voices available, run the [synthetic speech checks](docs/live-ai.md#two-minute-speech-replay) separately.

```powershell
Push-Location Back-end
powershell.exe -NoProfile -File tools/evaluate-speech.ps1 -Live
Pop-Location

Push-Location Front-end/src-tauri
cargo test --lib paced_live_replay -- --ignored --nocapture
Pop-Location
```

Use synthetic meeting data only. The live integration script `Back-end/_live_integration.py` creates and deletes remote resources. It requires explicit authorization for the target project.

### Latest synthetic replay

A two-minute replay on an Intel Core i5-1335U matched all 20 scripted remote speaker turns and dropped no preview blocks. Median delay from the estimated end of speech to native caption availability was **2.75 seconds**. The first caption arrived after **12.4 seconds**.

This test used four repeated English sentences and simulated microphone overlap. It excluded physical audio devices and dashboard rendering. See the [verification notes](docs/changelog.md) for the test conditions and limitations.

## Roadmap

| Phase | Status | Next milestone |
| --- | --- | --- |
| 0–2 · Foundation, capture, and backend | Core implementation complete | Continue end-to-end verification alongside live AI |
| 3A · Post-meeting processing | Performance work deferred | Deliver a labeled 30-minute transcript within five minutes after upload |
| 3B · Real-time AI | Active development | Verify Windows devices, signed-in controls, upload recovery, and longer calls |
| 4 · Meeting review | In progress | Add synchronized playback, editable speakers, and complete review tabs |
| 5 · Intelligence and sync | Planned | Generated summaries, tasks, cited answers, Google Calendar, and semantic search |
| 6 · Collaboration and release | Planned | Shared workspaces, security and reliability checks, Windows installer, and pilot |

The [task tracker](plans/task.md) records individual checks and remaining blockers.

## Repository guide

| Path | Contents |
| --- | --- |
| [Front-end/src](Front-end/src) | React and TypeScript dashboard, floating bar, and live meeting view |
| [Front-end/src-tauri/src](Front-end/src-tauri/src) | Rust window management, audio capture, encryption, authentication, and uploads |
| [Back-end/app](Back-end/app) | FastAPI routes, access control, persistence, and storage |
| [Back-end/app/workers](Back-end/app/workers) | Live inference, Celery jobs, audio processing, and speech models |
| [Back-end/migrations](Back-end/migrations) | Alembic revisions and dashboard SQL |
| [Back-end/tests](Back-end/tests) and [Back-end/tools](Back-end/tools) | Automated tests and synthetic speech evaluations |

## Documentation

- [Product requirements](docs/PRD.md) and [desktop experience](docs/uiux.md)
- [System architecture](docs/architecture.md) and [database design](docs/database.md)
- [Background worker operations](docs/phase3.md) and [Live AI guide](docs/live-ai.md)
- [Technical decisions](docs/decisions.md) and [changelog](docs/changelog.md)
- [Contributor instructions](AGENTS.md) and [working style](docs/ponytail.md)
