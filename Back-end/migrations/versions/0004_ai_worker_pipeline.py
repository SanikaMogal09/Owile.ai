"""One durable job per meeting and pipeline, with recoverable worker leases."""
from pathlib import Path
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    sql = Path(__file__).parents[1] / "0004_ai_worker_pipeline.sql"
    for stmt in sql.read_text(encoding="utf8").split(";"):
        if stmt.strip():
            op.execute(stmt)


def downgrade():
    # Refuse a destructive downgrade while meeting-only jobs exist.
    op.execute("ALTER TABLE processing_jobs ALTER COLUMN recording_id SET NOT NULL")
    op.execute("DROP POLICY meeting_pipeline_read ON processing_jobs")
    op.execute("DROP INDEX uq_transcript_sequence")
    op.execute("DROP INDEX uq_pipeline_meeting")
    op.execute("ALTER TABLE processing_jobs DROP CONSTRAINT processing_job_target")
    for name in ("meeting_id", "stage", "progress", "next_attempt_at", "lease_until",
                 "claim_token", "language", "retry_speakers"):
        op.drop_column("processing_jobs", name)
