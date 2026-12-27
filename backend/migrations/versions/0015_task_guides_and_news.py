"""full guides for tasks, and what a joiner has not looked at yet"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

SEEN = ("manager_seen_at", "buddy_seen_at", "hr_seen_at")


def upgrade() -> None:
    # Saved AI text only. It is written again, in the new form, when a task is next opened.
    op.execute("DELETE FROM task_explanations")
    op.drop_column("task_explanations", "steps")
    op.add_column("task_explanations", sa.Column("guide", postgresql.JSONB(), nullable=False))
    op.add_column("shared_items", sa.Column("opened_at", sa.DateTime(timezone=True)))
    op.add_column("buddy_calls", sa.Column("responded_at", sa.DateTime(timezone=True)))
    for name in SEEN:
        op.add_column("onboarding_assignments", sa.Column(name, sa.DateTime(timezone=True)))
    # Older messages and feedback have been on screen already. Only what comes next is new.
    op.execute(
        "UPDATE onboarding_assignments"
        " SET manager_seen_at = now(), buddy_seen_at = now(), hr_seen_at = now()"
    )


def downgrade() -> None:
    for name in SEEN:
        op.drop_column("onboarding_assignments", name)
    op.drop_column("buddy_calls", "responded_at")
    op.drop_column("shared_items", "opened_at")
    op.execute("DELETE FROM task_explanations")
    op.drop_column("task_explanations", "guide")
    op.add_column("task_explanations", sa.Column("steps", postgresql.JSONB(), nullable=False))
