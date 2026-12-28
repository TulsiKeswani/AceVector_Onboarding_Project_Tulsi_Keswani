"""what was done, sent with a task for review"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("task_instances", sa.Column("submission_note", sa.String(2000)))
    op.add_column("task_instances", sa.Column("submission_link", sa.String(2048)))
    op.create_check_constraint(
        op.f("ck_task_instances_submission_link_is_http"),
        "task_instances",
        "submission_link IS NULL OR submission_link ~* '^https?://'",
    )


def downgrade() -> None:
    connection = op.get_bind()
    written = "SELECT count(*) FROM task_instances WHERE submission_note IS NOT NULL"
    if connection.scalar(sa.text(written)):
        raise RuntimeError("Joiners have described their work. Going back would delete it.")
    op.drop_constraint(
        op.f("ck_task_instances_submission_link_is_http"), "task_instances", type_="check"
    )
    op.drop_column("task_instances", "submission_link")
    op.drop_column("task_instances", "submission_note")
