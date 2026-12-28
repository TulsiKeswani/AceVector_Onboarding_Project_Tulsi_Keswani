"""a set time for steps that happen as a session, and reminders to whoever holds a step up"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

# The shared steps that someone holds for the joiner. The catalog marks them for new databases.
SESSIONS = (
    "business_orientation",
    "workspace_setup",
    "meet_buddy_team",
    "job_training",
    "posh_pii_training",
)


def upgrade() -> None:
    op.add_column(
        "template_tasks",
        sa.Column("needs_session", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute(
        sa.text("UPDATE template_tasks SET needs_session = true WHERE key IN :keys").bindparams(
            sa.bindparam("keys", SESSIONS, expanding=True)
        )
    )
    op.add_column("task_instances", sa.Column("session_at", sa.DateTime(timezone=True)))
    op.add_column("task_instances", sa.Column("session_place", sa.String(500)))
    op.add_column("task_instances", sa.Column("reminded_at", sa.DateTime(timezone=True)))
    op.create_check_constraint(
        op.f("ck_task_instances_session_has_place"),
        "task_instances",
        "(session_at IS NULL) = (session_place IS NULL)",
    )


def downgrade() -> None:
    connection = op.get_bind()
    planned = "SELECT count(*) FROM task_instances WHERE session_at IS NOT NULL"
    if connection.scalar(sa.text(planned)):
        raise RuntimeError("Sessions have been planned. Going back would delete their times.")
    op.drop_constraint(op.f("ck_task_instances_session_has_place"), "task_instances", type_="check")
    op.drop_column("task_instances", "reminded_at")
    op.drop_column("task_instances", "session_place")
    op.drop_column("task_instances", "session_at")
    op.drop_column("template_tasks", "needs_session")
