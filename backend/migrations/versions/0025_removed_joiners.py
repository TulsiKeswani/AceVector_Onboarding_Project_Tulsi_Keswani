"""HR can remove a joiner and bring them back"""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

TABLE, CHECK = "onboarding_assignments", "ck_onboarding_assignments_status"


def upgrade() -> None:
    op.drop_constraint(CHECK, TABLE)
    op.create_check_constraint(op.f(CHECK), TABLE, "status IN ('active', 'completed', 'removed')")
    op.add_column(TABLE, sa.Column("removed_at", sa.DateTime(timezone=True)))
    op.add_column(TABLE, sa.Column("removal_reason", sa.String(500)))


def downgrade() -> None:
    op.drop_column(TABLE, "removal_reason")
    op.drop_column(TABLE, "removed_at")
    op.execute("UPDATE onboarding_assignments SET status = 'completed' WHERE status = 'removed'")
    op.drop_constraint(CHECK, TABLE)
    op.create_check_constraint(op.f(CHECK), TABLE, "status IN ('active', 'completed')")
