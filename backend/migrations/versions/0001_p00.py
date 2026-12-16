"""P00 synthetic foundation."""
from alembic import op
import sqlalchemy as sa

revision = "0001_p00"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("p00_offering", sa.Column("id", sa.Text(), primary_key=True),
                    sa.Column("name", sa.Text(), nullable=False, unique=True))
    op.create_table("p00_work_item", sa.Column("id", sa.Text(), primary_key=True),
                    sa.Column("offering_id", sa.Text(), sa.ForeignKey("p00_offering.id"), nullable=False),
                    sa.Column("kind", sa.Text(), nullable=False),
                    sa.Column("state", sa.Text(), nullable=False),
                    sa.CheckConstraint("kind IN ('incident', 'case')", name="ck_p00_kind"),
                    sa.CheckConstraint("state IN ('open', 'closed')", name="ck_p00_state"))
    op.create_table("p00_job", sa.Column("id", sa.Text(), primary_key=True),
                    sa.Column("kind", sa.Text(), nullable=False),
                    sa.Column("status", sa.Text(), nullable=False),
                    sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
                    sa.CheckConstraint("kind = 'probe'", name="ck_p00_job_kind"),
                    sa.CheckConstraint(
                        "(status='queued' AND completed_at IS NULL) OR "
                        "(status='succeeded' AND completed_at IS NOT NULL)", name="ck_p00_job_state"))
    op.create_table("p00_worker_heartbeat", sa.Column("worker_key", sa.Text(), primary_key=True),
                    sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False))


def downgrade():
    for table in ("p00_worker_heartbeat", "p00_job", "p00_work_item", "p00_offering"):
        op.drop_table(table)
