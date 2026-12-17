-- Owlie.ai dashboard reference for migration 0002 (recordings upload support).
-- Apply in the Supabase SQL editor AFTER 001_initial_schema.sql.
-- (Alembic owns the actual schema via 0002_recordings_upload.py; this file
--  mirrors it for the dashboard + the auth/RLS objects Alembic shouldn't own.)

-- One recording row per track (system / mic) of a meeting.
alter table public.recordings
    add column if not exists track text not null default 'system',
    add column if not exists encrypted_key text,
    add column if not exists upload_id text,
    add column if not exists sha256 text,
    add column if not exists size_bytes bigint;

alter table public.recordings
    add constraint valid_track check (track in ('system','mic'));

alter table public.recordings
    add constraint uq_recording_meeting_track unique (meeting_id, track);

-- Storage bucket: private, per-user scoped paths (meetings/<owner>/<meeting>/<rec>).
-- Create in the dashboard if not present; RLS on the bucket grants access only
-- to the owner. Object paths are written by the backend; uploads go through
-- short-lived signed S3 URLs (service role), so no client bucket policy needed.
