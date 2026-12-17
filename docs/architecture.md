# System architecture: Owlie.ai — AI Meeting Desktop Companion

## Context
Owlie.ai is a Windows-first desktop meeting companion. A small floating toggle bar stays accessible while the user works in Zoom, Teams, or Meet. When the user explicitly starts a capture session, the companion records system playback audio and microphone audio, maintains session timing, and sends the recording to the backend. The speech pipeline generates a timestamped transcript and speaker diarization. Meeting data is stored securely and can be reviewed in the companion or the connected web workspace.

## Design baseline
Windows 10/11 first; Tauri + React + TypeScript + Rust desktop client; FastAPI backend; Supabase data platform; Celery + Redis background processing; Python speech/AI pipeline.

## High-level architecture

```
 WINDOWS DESKTOP COMPANION                     API LAYER                    BACKGROUND WORKERS              SUPABASE
 Tauri shell + React/TypeScript UI +           FastAPI modular monolith     Celery + Redis                 PostgreSQL, Auth, Storage
 Rust native layer                             stateless, HTTPS             FFmpeg, faster-whisper,        RLS, pgvector
 Floating toggle bar, main window,                                          pyannote.audio
 settings, session status, transcript preview
                                                Auth + upload coord           Job queue (Redis)
                                                Meeting/session APIs          Retries, idempotent jobs
                                                Calendar sync (OAuth)         per-user quotas
        ┌─────────────┐      HTTPS + JWT       ┌──────────────┐
        │ WASAPI       │ ─────────────────────▶ │ FastAPI      │ ──▶ Celery workers ──▶ Supabase Storage
        │ loopback +   │   signed upload URL    │              │ ──▶ PostgreSQL       (private buckets)
        │ microphone   │                        └──────────────┘
        └─────────────┘
        │ Rust native layer
        │ Session manager
        │ (buffer, pause/resume,
        │  crash recovery,
        │  encrypted temp files)
        └─────────────┘
```

## Architecture responsibilities

| Component | Responsibility |
|---|---|
| Tauri + React + TypeScript | Desktop window, compact floating bar, settings, session status, transcript preview, user interactions. |
| Rust native layer | Windows process/window observation, audio-device selection, WASAPI capture integration, local session lifecycle, secure IPC between UI and native functions. |
| Audio/session manager | Captures system and mic tracks, timestamps/buffers audio, writes temporary files, handles pause/resume/stop and interrupted sessions. |
| FastAPI | REST API, authentication-token validation, meeting/session metadata, upload coordination, authorization, processing status, signed upload/download workflow. |
| Supabase | PostgreSQL, Supabase Auth, private Storage, Row Level Security, pgvector for semantic search. |
| Celery + Redis | Queues long-running jobs and retries; prevents transcription and diarization from blocking API requests. |
| Python AI workers | FFmpeg, faster-whisper, pyannote.audio; later embeddings, LLM summaries, extraction and RAG. |

## End-to-end data flow

1. Launch — User launches the desktop companion. App initializes settings, audio devices, auth state, and local session manager.
2. Detect — App observes supported meeting app activity (process/window/audio signals). If a likely meeting is active, it presents a non-blocking prompt.
3. Confirm — User explicitly starts capture. Bar changes to Capturing state.
4. Capture — Rust/native capture layer records system audio and microphone audio as separate tracks, timestamps and buffers data, writes recoverable local session.
5. Stop — User stops capture. Session is finalized; audio files are validated; duration and track metadata recorded.
6. Upload — Desktop client obtains authenticated upload workflow from FastAPI and uploads to private Supabase Storage using secure signed URLs.
7. Queue — FastAPI creates/updates meeting and recording records, enqueues Celery processing job via Redis.
8. Process — Worker validates media, uses FFmpeg to normalize/extract audio, runs faster-whisper transcription and pyannote diarization, aligns transcript segments and speaker turns.
9. Persist — Transcript segments, speaker labels, timestamps, processing status, and recording metadata stored in PostgreSQL; original media remains in private Storage.
10. Review — User opens meeting record to play audio, inspect timestamped transcript, correct speaker names, view summary, and access Q&A.

## External services and platforms

| Service | Role |
|---|---|
| Zoom, Teams, Meet | Audio captured locally from the Windows device. No platform API needed for MVP. |
| Google Calendar API | OAuth 2.0, read events for meeting detection and session prompting. No calendar writes. |
| LLM runtime | Ollama open models (provider swappable, disclosed to users). Summaries, task extraction, Q&A, embeddings. |

## Security and operations

- Explicit start and visible recording state at all times during capture.
- TLS for network transfer; encryption at rest via Supabase.
- Supabase Row Level Security; private storage buckets; short-lived signed URLs.
- Audit events for sensitive actions.
- Retention and deletion controls for recordings and transcripts.
- Docker deploy; GPU workers for AI pipeline; WER and DER tracking for quality monitoring.

## Stack

| Layer | Technology | Why |
|---|---|---|
| Desktop shell | Tauri | Lightweight desktop packaging and native integration. |
| Desktop UI | React + TypeScript | Reusable UI for toggle bar and web workspace. |
| Native Windows | Rust + WASAPI | Process/window observation, audio capture, session control. |
| Backend | Python + FastAPI | API layer and natural integration with Python AI tooling. |
| Database / Auth | Supabase PostgreSQL + Supabase Auth | Relational data, authentication and RLS. |
| Object storage | Supabase Storage | Private recording storage and signed access. |
| Vector search | pgvector (later phase) | Embeddings for semantic meeting search / RAG. |
| Background jobs | Celery + Redis | Long-running media and AI jobs, retries and queueing. |
| Media | FFmpeg | Probe, extract, normalize and convert audio. |
| Speech-to-text | faster-whisper | Timestamped speech transcription. |
| Diarization | pyannote.audio | Speaker-turn segmentation. |
| LLM / RAG | Ollama + open models; LangChain; Sentence Transformers | Summaries, extraction, embeddings and question answering. |
| Packaging | Docker; Git | Repeatable backend deployment and source control. |

## Feasibility and key risks

| Risk / challenge | Mitigation |
|---|---|
| Audio routing varies by device | Test WASAPI shared-mode loopback, device changes, headsets and process-loopback availability; expose device selection and diagnostic logs. |
| System audio contains unrelated sounds | Use process-loopback when supported; otherwise explain capture scope and allow user to mute/pause or select output device. |
| Speaker diarization is imperfect | Use post-session refinement, anonymous speaker labels, editable mapping and quality evaluation on real meeting samples. |
| Long recordings are resource intensive | Chunk/queue processing, enforce upload limits, monitor worker resources and benchmark model sizes. |
| Network interruption | Keep local recording until upload verification; implement resumable uploads, retries and cleanup policy. |
| Privacy / consent obligations | Explicit capture, visible indicator, participant notice, user controls, retention policy and legal/policy review. |
| Platform-specific changes | Do not depend on app window names alone; make meeting detection modular and keep manual start available. |

## Build order

1. Tauri shell: tray/floating window, Rust WASAPI system capture, microphone capture, local audio files.
2. Session reliability: pause/resume/stop, timestamps, track synchronization, device changes, crash recovery.
3. Backend foundation: FastAPI, Supabase Auth validation, schema, private Storage upload, session/recording APIs.
4. AI worker pipeline: Celery/Redis, FFmpeg, faster-whisper, pyannote, transcript alignment and persistence.
5. Meeting review UI: recording playback, transcript timeline, speaker labels, speaker renaming, processing states.
6. Intelligence features: AI summaries, task extraction, Q&A with timestamp citations, calendar sync.
7. Hardening and release: security, privacy, performance, compatibility testing, installer, documentation and pilot release.

## Phase 3 implementation
The 2026-12-18 [live AI extension](live-ai.md) also runs a separate local, network-disabled inference container during explicitly enabled recordings. A bounded Rust channel sends PCM via private pipes. The dashboard reads ephemeral captions and notes through Tauri. The upload and durable job path below remains authoritative for post-session results.

See [worker operations](phase3.md). The API stores the pipeline job with the final verified track. Celery beat periodically dispatches its ID through private Redis. The worker uses the PostgreSQL connection and server-signed S3 reads, checks recording integrity, mixes the decrypted PCM tracks, and runs local speech models. A missing diarization model produces a partial job with a usable transcript. Authenticated review endpoints return owner-scoped status, segments and speakers.

## Desktop Google sign-in

In Supabase Auth URL Configuration, allow the exact additional redirect URL `http://127.0.0.1:43821/auth/callback`. Leave the site URL unchanged. In Google Cloud the provider redirect remains the Supabase Auth callback at `https://<project-ref>.supabase.co/auth/v1/callback`. Supabase manages the Google credentials.

The desktop reads the public project address from GET `/api/v1/auth/oauth/google`, opens the system browser and receives a short-lived code. POST to the same endpoint takes JSON fields `code` and `code_verifier`. The API returns the Supabase email and access token to the native session store. Do not log request or response bodies. The desktop API defaults to port 8000. If app-data `settings.json` specifies `api_base`, start the service at that address.
