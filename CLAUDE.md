# Project instructions: Owlie.ai — AI Meeting Desktop Companion

Windows-first desktop app that captures authorized meeting audio via a floating toggle bar, transcribes conversations, identifies speaker turns, and saves searchable meeting records. Built with Tauri + React + TypeScript + Rust desktop client, FastAPI backend, Supabase data platform, Celery + Redis workers, and Python speech/AI pipeline.

## Working style: ponytail (always on)
Load the `ponytail` skill in **full** mode at the start of every coding session and follow `docs/ponytail.md`: climb the ladder (skip / reuse / base library / platform / existing dependency / one line / minimum code), mark shortcuts with `// ponytail:` comments, never cut validation, data-loss handling, security, consent or safety rules. Save tokens: read only the docs the task needs, read by range or search, code first, then at most three lines of explanation.

## Read before working (only what the task needs)
- `docs/ponytail.md`: coding style and token rules. Always.
- `docs/PRD.md`: what we build and for whom.
- `docs/architecture.md`: services, data flow, stack. Follow it.
- `docs/database.md`: schema. Schema changes need a migration and a note in `docs/decisions.md`.
- `docs/uiux.md`: screens and interaction rules.
- `plans/task.md`: current phase and next task.

## Stack (do not add frameworks without approval)
Tauri (Rust shell) + React + TypeScript desktop client, FastAPI backend, Supabase (PostgreSQL + Auth + Storage), Celery + Redis workers, and Python speech/AI pipeline.
Project region: `ap-northeast-1` (Tokyo). S3 presigning must use this region.
Tools:
- `supabase` CLI v3.6.0 (`npm install -g supabase`) — authenticated with `SUPABASE_ACCESS_TOKEN` env var. Available for live integration testing.
Layout:
- `Front-end/` — Tauri + React + TypeScript desktop app (`src-tauri/` Rust layer).
- `Back-end/` — FastAPI service (`app/`, `pyproject.toml`, `.env`), Celery workers (Phase 3), Alembic migrations (`migrations/versions/`).
- `Owlie.sln` — .NET solution at repo root with `Back-end/Owlie.Core` (shared entities/business rules) and `Back-end/Owlie.Core.Tests` (xunit). Business rules never live in UI code.
- `.env` files are gitignored; `.env.example` lists the variable names.

## Authentication (SaaS — every user has their own login)
- Supabase Auth: email/password + Google OAuth (PKCE). Frontend signs in via Supabase Auth; receives a user JWT.
- Backend validates the Supabase JWT against the JWKS endpoint (`app/core/auth.py`, `get_current_user`); RLS enforces per-user/per-workspace data access in Postgres.
- The desktop client uses `SUPABASE_PUBLISHABLE_KEY` + the user's JWT only. `SUPABASE_SECRET_KEY` / service role key is **server-side only** — never ship it to the client.
- S3 presigning (server-side): Supabase's S3-compatible API uses **generated S3 access keys** (Access Key ID + Secret Access Key from the dashboard Storage → Settings → S3), not the API keys above. The project ref is used as the access key ID with a session token (user JWT) for user-scoped RLS-aware access. Presigned part-PUT URLs are short-lived; the client never sees S3 credentials.
- Schema changes: write an Alembic migration in `Back-end/migrations/versions/`, keep `migrations/001_initial_schema.sql` in sync for the dashboard, and note it in `docs/decisions.md` + `docs/database.md`.
- Integration testing: use `supabase db query --remote <ref> --read-only` for live DB verification (no local Postgres port needed). Never run `--yes` on mutations without explicit user approval.

## Workflow
1. Read the task in `plans/task.md` and the docs it touches.
2. Write a short plan, then implement one module at a time in small steps.
3. Run `dotnet build` and `dotnet test` (for .NET parts), `pytest` or equivalent for Python. A task is not done until both pass.
   Before closing a phase, run `/ponytail-review` on the diff.
4. Update `plans/task.md`, `docs/changelog.md`, and `docs/decisions.md` when a decision was made.

## Rules
- Meeting audio can contain confidential or personal information. Never use real meeting data in code, tests, fixtures or screenshots. Use dummy data only.
- Never hardcode secrets (Supabase keys, LLM API keys, Google OAuth secrets, connection strings). They go in settings or environment variables. `.env.example` lists the names.
- PNDT rules from the prior project do not apply here, but meeting data is still sensitive. Never hard-delete meeting records. Edits go to `AuditLog`.
- Timestamps stored in UTC; local timezone conversion at display layer.
- Keep it simple: no interfaces with one implementation, no new dependencies when a few lines will do.
- Consent-first design: nothing records until the user explicitly presses Start. Recording state must always be visible.
- Do not rewrite working code unnecessarily. Do not mark tasks complete without verification.
