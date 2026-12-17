"""Soft-delete meetings and filter authenticated REST reads."""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("meetings", sa.Column("deleted_at", sa.DateTime(timezone=True)))
    op.execute("CREATE POLICY active_meetings_only ON public.meetings AS RESTRICTIVE "
               "FOR SELECT USING (deleted_at IS NULL)")


def downgrade():
    op.execute("DROP POLICY active_meetings_only ON public.meetings")
    op.drop_column("meetings", "deleted_at")
