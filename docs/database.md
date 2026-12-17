# Database

Supabase PostgreSQL (PostgreSQL with Row Level Security). **All schema changes go through Alembic** — write a migration in `Back-end/migrations/versions/` (models: `Back-end/app/core/models.py`), then apply with `alembic upgrade head`. Keep `migrations/001_initial_schema.sql` (Supabase dashboard reference, includes RLS policies + FKs to `auth.users`) in sync. Original recordings live in Supabase private Storage; the DB stores paths and metadata.

## Migrations

- `migrations/env.py` — async Alembic env, reads `DATABASE_URL` from `Back-end/.env` (converted to `postgresql+asyncpg://`).
- `migrations/versions/0001_initial_schema.py` — initial tables (no FKs to `auth.users`; those are in the SQL reference because Alembic shouldn't own the `auth` schema).
- RLS policies and `auth.users` foreign keys are applied via `001_initial_schema.sql` in the Supabase dashboard; note each change here and in `docs/decisions.md`.

## Tables

| Table | Key columns | Notes |
|---|---|---|
| `profiles` | user_id (auth FK), display_name, preferences, created_at | Linked to Supabase Auth. |
| `workspaces` | id, name, owner_id, created_at | Optional for single-user-first MVP; supports team expansion. |
| `workspace_members` | workspace_id, user_id, role | Enforces membership and access boundaries. |
| `meetings` | id, owner_id/workspace_id, title, source_app, started_at, ended_at, status, deleted_at | Status: Recording, Uploading, Processing, Completed, Failed. |
| `recordings` | id, meeting_id, track (system/mic, unique per meeting), storage_path, duration, format, audio_track_metadata, upload_status, encrypted_key, upload_id, sha256, size_bytes | One row per track; path to private Storage object; `encrypted_key` holds the AES-wrapped session key (server custody for Phase 3). |
| `speakers` | id, meeting_id, speaker_key, display_name (nullable), mapping_confidence | speaker_key is the anonymous label from pyannote (e.g. SPEAKER_00). |
| `transcript_segments` | id, meeting_id, speaker_id (nullable), start_ms, end_ms, text, sequence_no | start_ms <= end_ms. Belongs to one meeting. |
| `processing_jobs` | id, recording_id, job_type, status, attempts, error_code, timestamps | Idempotent; guarded against duplicate completion. |
| `audit_events` | actor_id, workspace_id, action, resource_type, resource_id, created_at | Record sensitive changes. |

## Relationships

```
profiles 1─* meetings 1─* recordings
                        1─* speakers
                        1─* transcript_segments
workspaces 1─* workspace_members (*─1 profiles)
meetings *─1 profiles (owner)
recordings *─1 meetings
speakers *─1 meetings
transcript_segments *─1 meetings
                       *─1 speakers (nullable)
processing_jobs *─1 recordings
```

## Indexes

- `meetings(owner_id, started_at)`: user's meeting list.
- `meetings(workspace_id, started_at)`: workspace meeting list.
- `transcript_segments(meeting_id, start_ms)`: transcript timeline queries.
- `speakers(meeting_id)`: speaker list per meeting.
- `processing_jobs(status)`: job queue monitoring.

## Rules

- Soft delete only. No hard deletes.
- A transcript segment must belong to one meeting and have start_ms <= end_ms.
- Speaker IDs must belong to the same meeting as their transcript segments.
- A recording storage path must be private and scoped to its authorized owner/workspace.
- Processing jobs must be idempotent or guarded against duplicate completion.
- Deleting a meeting should follow a documented retention/deletion policy for its recording, transcript, embeddings, and derived data.
- Every workspace-scoped read must validate membership; similarity search must never bypass authorization.
- All timestamps stored in UTC; local timezone conversion done at display layer.

## Live verification on 2026-12-17
All nine public tables have RLS enabled. The deployed 13 public policies use a workspace helper to avoid recursion. The original 001 script predates this repair. Do not replay it on the repaired project. The 0002 dashboard migration added the missing upload columns and constraints. Check the Alembic revision separately before future upgrades.

The private recordings bucket has INSERT and SELECT policies. New keys use `{user_id}/{meeting_id}-{track}.bin`. Preserve existing stored paths. The latest check found authenticated SELECT on all nine tables and INSERT/UPDATE on profiles. Meeting mutations run through FastAPI. No additional grants were required.

### Migration 0003
Use the Alembic revision or the matching dashboard SQL once per database. The live project received the dashboard SQL. The nullable UTC timestamp `meetings.deleted_at` marks deletion. The restrictive SELECT policy `active_meetings_only` hides deleted meetings and dependent records whose policies require a visible meeting. FastAPI also checks the timestamp because the backend database role can bypass RLS. Soft deletion preserves objects and audit history.

### Migration 0004
The live dashboard SQL and Alembic revision use the same 0004 SQL. Apply it once. Processing jobs accept either a legacy recording reference or a meeting reference. One pipeline row per meeting stores stage, progress, attempts, next_attempt_at, lease_until, claim_token, language and retry_speakers. Meeting owners can read their active meeting jobs under RLS. Ordered segments are unique by meeting and sequence number. Application code checks deletion, lease validity and claim identity before transactional publication. The downgrade intentionally refuses to discard meeting-only jobs.
