-- Apply once after 0002, or use the corresponding Alembic revision.
ALTER TABLE public.meetings ADD COLUMN deleted_at timestamptz;
CREATE POLICY active_meetings_only ON public.meetings AS RESTRICTIVE
    FOR SELECT USING (deleted_at IS NULL);
