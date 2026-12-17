ALTER TABLE public.processing_jobs
    ALTER COLUMN recording_id DROP NOT NULL,
    ADD COLUMN meeting_id uuid REFERENCES public.meetings(id) ON DELETE CASCADE,
    ADD COLUMN stage text NOT NULL DEFAULT 'queued',
    ADD COLUMN progress integer NOT NULL DEFAULT 0 CHECK (progress BETWEEN 0 AND 100),
    ADD COLUMN next_attempt_at timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN lease_until timestamptz,
    ADD COLUMN claim_token uuid,
    ADD COLUMN language text,
    ADD COLUMN retry_speakers boolean NOT NULL DEFAULT false,
    ADD CONSTRAINT processing_job_target CHECK (recording_id IS NOT NULL OR meeting_id IS NOT NULL);
CREATE UNIQUE INDEX uq_pipeline_meeting ON public.processing_jobs(meeting_id, job_type);
CREATE UNIQUE INDEX uq_transcript_sequence ON public.transcript_segments(meeting_id,sequence_no);
CREATE POLICY meeting_pipeline_read ON public.processing_jobs FOR SELECT TO authenticated
    USING (EXISTS (SELECT 1 FROM public.meetings m WHERE m.id = processing_jobs.meeting_id
                  AND m.owner_id = auth.uid() AND m.deleted_at IS NULL));
