"""The manager's 90-day review, and sessions that the joiner missed"""

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "task_instances",
        sa.Column("missed_sessions", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_table(
        "journey_reviews",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "assignment_id",
            sa.Uuid(),
            sa.ForeignKey("onboarding_assignments.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("author_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("rating", sa.String(32), nullable=False),
        sa.Column("summary", sa.String(500), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "rating IN ('very_good', 'good', 'needs_improvement')",
            name=op.f("ck_journey_reviews_rating"),
        ),
    )


def downgrade() -> None:
    op.drop_table("journey_reviews")
    op.drop_column("task_instances", "missed_sessions")
