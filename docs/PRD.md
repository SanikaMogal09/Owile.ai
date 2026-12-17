# PRD: Owlie.ai — AI Meeting Desktop Companion

## Problem
Professionals attend online meetings across Zoom, Microsoft Teams, Google Meet, and other platforms. Important discussion points, commitments, speaker context, and decisions are easily forgotten or scattered across notes and separate recordings. Existing platform-specific features may not provide one consistent, searchable history across all meeting tools. Users need a simple way to capture authorized meeting audio, identify speaker turns, preserve timestamps, and retrieve the conversation later.

## Users
| User | Main job |
|---|---|
| Individual professional | Capture meetings, review transcripts, find past decisions |
| Team lead | Manage shared workspace meetings, assign tasks from discussions |
| Small team | Shared meeting library, speaker labels, cross-meeting search |

## Vision
A lightweight Windows desktop companion that sits unobtrusively in the system tray with a floating toggle bar. One click starts recording; the AI pipeline turns conversations into organized meeting knowledge — timestamped transcripts, speaker identification, summaries, action items, and searchable archives.

## MVP Scope (v1.0)

**P0: Core capture and transcription**
1. Floating toggle bar: always-on-top compact control; start, pause, resume, stop; elapsed timer; recording indicator; open main window.
2. Consent-first capture: explicit Start button; visible recording state; participant-notice guidance; nothing records until user confirms.
3. Audio capture: WASAPI loopback (system audio) + microphone capture as separate synchronized tracks via Rust native layer.
4. Meeting detection: best-effort detection of Zoom, Teams, Meet process/window/audio activity. Detection prompts only — never silent recording.
5. Local session management: session IDs, timestamps, buffering, encrypted temporary files, crash recovery, retry on network failure.
6. Secure upload: signed URL upload to private Supabase Storage; resumable with retry; original recording deleted from client after verified upload.
7. Transcription: faster-whisper speech-to-text producing timestamped text segments.
8. Speaker diarization: pyannote.audio speaker-turn segmentation with anonymous labels (SPEAKER_00, etc.); user can rename.
9. Meeting review: playback, timestamped transcript, speaker labels, basic search within a meeting.
10. Live AI alongside post-session review (scope change 2026-12-18). Offer opt-in draft captions, provisional speaker labels, live summaries, decisions, tasks and meeting questions. Keep explicit Start, visible controls and separate final processing. See [current preview and limitations](live-ai.md).

**P1: Intelligence and delivery**
11. AI summary: auto-generated meeting summary with key decisions and action items.
12. Tasks (editable): extract action items from transcript; user can add, edit, complete.
13. Q&A chat: ask questions about the meeting with timestamp-cited answers.
14. Calendar sync: Google Calendar OAuth import; meeting detection from calendar events.

**P2: Workspace and collaboration**
15. Web workspace: shared meeting library, playback, transcript editor, cross-meeting search (pgvector embeddings).
16. Team workspaces: workspace ownership, member roles, shared meeting history.

## MVP Exclusions
- Hosting video calls or replacing Zoom/Teams/Meet.
- Direct Zoom/Teams/Meet API integration for bot-based recording.
- macOS support (Windows 10/11 first).
- Multi-language or code-switching transcription beyond the model's capability.
- Advanced enterprise analytics, admin controls, compliance reporting.
- Automatic recording without user confirmation.

## Success Criteria
- User launches the app, minimizes to tray, sees the floating toggle bar within 2 seconds.
- Starting a capture session takes one click; recording indicator is visible at all times.
- A 30-minute meeting produces a timestamped transcript with speaker labels within 5 minutes of upload.
- Users can search within a meeting transcript and find specific topics.
- Recordings survive a temporary network outage (local buffering + resumable upload).
- Cross-user access tests confirm users cannot access recordings they are not authorized to view.

## Platform
- Windows 10/11 desktop (Tauri shell).
- Backend: FastAPI on server infrastructure (Docker).
- Data: Supabase (PostgreSQL, Auth, Storage).
- Background workers: Celery + Redis.

## Source
System Design Document (prepared 5 December 2026), App Workflow diagram, System Architecture diagram, UI mockup (Owlie.ai Desktop Companion UI).
