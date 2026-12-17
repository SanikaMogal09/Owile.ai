"""Recordings upload support: per-track rows, key custody, S3 multipart state.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-09
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # One recording row per track (system / mic) of a meeting.
    op.add_column("recordings", sa.Column("track", sa.String(length=10),
                                          nullable=False, server_default="system"))
    op.create_check_constraint("valid_track", "recordings",
                               "track in ('system','mic')")
    op.create_unique_constraint("uq_recording_meeting_track",
                                "recordings", ["meeting_id", "track"])
    # AES-wrapped session key (server KMS custody so Phase 3 workers decrypt).
    op.add_column("recordings", sa.Column("encrypted_key", sa.Text()))
    # S3 multipart state + verification.
    op.add_column("recordings", sa.Column("upload_id", sa.Text()))
    op.add_column("recordings", sa.Column("sha256", sa.Text()))
    op.add_column("recordings", sa.Column("size_bytes", sa.BigInteger()))


def downgrade() -> None:
    for col in ["size_bytes", "sha256", "upload_id", "encrypted_key", "track"]:
        op.drop_column("recordings", col)
    op.drop_constraint("uq_recording_meeting_track", "recordings")
    op.drop_constraint("valid_track", "recordings")
