-- Owlie.ai database schema
-- Run via Supabase SQL Editor or migration

-- Profiles (extends Supabase Auth users)
create table if not exists public.profiles (
    user_id uuid references auth.users(id) on delete cascade primary key,
    display_name text,
    preferences jsonb default '{}'::jsonb,
    created_at timestamptz default now()
);

-- Workspaces
create table if not exists public.workspaces (
    id uuid primary key default gen_random_uuid(),
    name text not null,
    owner_id uuid references auth.users(id) on delete cascade not null,
    created_at timestamptz default now()
);

-- Workspace members
create table if not exists public.workspace_members (
    workspace_id uuid references public.workspaces(id) on delete cascade,
    user_id uuid references auth.users(id) on delete cascade,
    role text not null default 'member',
    created_at timestamptz default now(),
    primary key (workspace_id, user_id)
);

-- Meetings
create table if not exists public.meetings (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid references auth.users(id) on delete set null,
    workspace_id uuid references public.workspaces(id) on delete set null,
    title text,
    source_app text,
    started_at timestamptz not null,
    ended_at timestamptz,
    status text not null default 'Recording',
    created_at timestamptz default now()
);

-- Recordings
create table if not exists public.recordings (
    id uuid primary key default gen_random_uuid(),
    meeting_id uuid references public.meetings(id) on delete cascade not null,
    storage_path text not null,
    duration_seconds integer,
    format text,
    audio_track_metadata jsonb default '{}'::jsonb,
    upload_status text not null default 'pending',
    created_at timestamptz default now()
);

-- Speakers
create table if not exists public.speakers (
    id uuid primary key default gen_random_uuid(),
    meeting_id uuid references public.meetings(id) on delete cascade not null,
    speaker_key text not null,
    display_name text,
    mapping_confidence float8,
    created_at timestamptz default now(),
    unique (meeting_id, speaker_key)
);

-- Transcript segments
create table if not exists public.transcript_segments (
    id uuid primary key default gen_random_uuid(),
    meeting_id uuid references public.meetings(id) on delete cascade not null,
    speaker_id uuid references public.speakers(id) on delete set null,
    start_ms integer not null,
    end_ms integer not null,
    text text not null,
    sequence_no integer not null,
    created_at timestamptz default now(),
    constraint start_before_end check (start_ms <= end_ms)
);

-- Processing jobs
create table if not exists public.processing_jobs (
    id uuid primary key default gen_random_uuid(),
    recording_id uuid references public.recordings(id) on delete cascade not null,
    job_type text not null,
    status text not null default 'queued',
    attempts integer not null default 0,
    error_code text,
    error_message text,
    created_at timestamptz default now(),
    updated_at timestamptz default now(),
    completed_at timestamptz
);

-- Audit events
create table if not exists public.audit_events (
    id uuid primary key default gen_random_uuid(),
    actor_id uuid references auth.users(id) on delete set null,
    workspace_id uuid references public.workspaces(id) on delete set null,
    action text not null,
    resource_type text,
    resource_id uuid,
    metadata jsonb default '{}'::jsonb,
    created_at timestamptz default now()
);

-- Indexes
create index if not exists idx_meetings_owner on public.meetings(owner_id, started_at desc);
create index if not exists idx_meetings_workspace on public.meetings(workspace_id, started_at desc);
create index if not exists idx_transcript_segments_meeting on public.transcript_segments(meeting_id, start_ms);
create index if not exists idx_speakers_meeting on public.speakers(meeting_id);
create index if not exists idx_processing_jobs_status on public.processing_jobs(status);
create index if not exists idx_audit_events_actor on public.audit_events(actor_id, created_at desc);

-- RLS enabled
alter table public.profiles enable row level security;
alter table public.workspaces enable row level security;
alter table public.workspace_members enable row level security;
alter table public.meetings enable row level security;
alter table public.recordings enable row level security;
alter table public.speakers enable row level security;
alter table public.transcript_segments enable row level security;
alter table public.processing_jobs enable row level security;
alter table public.audit_events enable row level security;

-- RLS policies
create policy "Users manage own profile" on public.profiles
    for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

create policy "Workspace owners full access" on public.workspaces
    for all using (
        auth.uid() = owner_id
        or exists (
            select 1 from public.workspace_members wm
            where wm.workspace_id = workspaces.id and wm.user_id = auth.uid()
        )
    );

create policy "Members view workspace" on public.workspace_members
    for select using (
        exists (
            select 1 from public.workspaces w
            where w.id = workspace_id and (w.owner_id = auth.uid()
                or exists (select 1 from public.workspace_members wm2 where wm2.workspace_id = w.id and wm2.user_id = auth.uid()))
        )
    );

create policy "Users manage own meetings" on public.meetings
    for all using (
        auth.uid() = owner_id
        or exists (
            select 1 from public.workspace_members wm
            join public.workspaces ws on ws.id = wm.workspace_id
            where wm.user_id = auth.uid() and meetings.workspace_id = ws.id
        )
    );

create policy "Meeting owners manage recordings" on public.recordings
    for all using (
        exists (
            select 1 from public.meetings m
            where m.id = recordings.meeting_id and m.owner_id = auth.uid()
        )
    );

create policy "Meeting owners manage speakers" on public.speakers
    for all using (
        exists (
            select 1 from public.meetings m
            where m.id = speakers.meeting_id and m.owner_id = auth.uid()
        )
    );

create policy "Meeting owners manage transcripts" on public.transcript_segments
    for all using (
        exists (
            select 1 from public.meetings m
            where m.id = transcript_segments.meeting_id and m.owner_id = auth.uid()
        )
    );

create policy "Meeting owners view jobs" on public.processing_jobs
    for all using (
        exists (
            select 1 from public.recordings r
            join public.meetings m on m.id = r.meeting_id
            where r.id = processing_jobs.recording_id and m.owner_id = auth.uid()
        )
    );

create policy "Users view own audit events" on public.audit_events
    for select using (auth.uid() = actor_id);
