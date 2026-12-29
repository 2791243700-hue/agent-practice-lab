"""Durable weekly occurrences and one inbox row per occurrence."""

from alembic import op
import sqlalchemy as sa

revision = "0002_practice_inbox"
down_revision = "0001_initial"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "schedule_occurrences",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("owner_id", sa.String(), nullable=False),
        sa.Column("attempt_id", sa.String(), nullable=False),
        sa.Column("schedule_id", sa.String(), nullable=False),
        sa.Column("scheduled_at_utc", sa.String(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.UniqueConstraint("attempt_id", "schedule_id", "scheduled_at_utc", name="one_weekly_occurrence"),
    )
    op.create_table(
        "practice_inbox",
        sa.Column("occurrence_id", sa.String(), sa.ForeignKey("schedule_occurrences.id"), primary_key=True),
        sa.Column("delivered_at", sa.String(), nullable=False),
        sa.Column("content", sa.String(), nullable=False),
    )


def downgrade():
    op.drop_table("practice_inbox")
    op.drop_table("schedule_occurrences")
