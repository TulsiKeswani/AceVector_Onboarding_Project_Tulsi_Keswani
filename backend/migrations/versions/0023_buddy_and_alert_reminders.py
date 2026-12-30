"""reminders about a missing buddy or an unanswered alert join HR's queue"""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

_KINDS = "'compliance_overdue', 'work_overdue', 'low_check_in', 'raised_by_hr', 'joiner_message'"
_NEW = "'no_buddy', 'alert_unanswered'"


def _allow(kinds: str) -> None:
    name = op.f("ck_escalations_kind")
    op.drop_constraint(name, "escalations", type_="check")
    op.create_check_constraint(name, "escalations", f"kind IN ({kinds})")


def upgrade() -> None:
    _allow(f"{_KINDS}, {_NEW}")


def downgrade() -> None:
    connection = op.get_bind()
    items = sa.table("escalations", sa.column("kind"), sa.column("decided_by"))
    new = items.c.kind.in_(["no_buddy", "alert_unanswered"])
    decided = sa.select(sa.func.count()).select_from(items)
    if connection.scalar(decided.where(new, items.c.decided_by.is_not(None))):
        raise RuntimeError("HR has decided on some of these. Going back would delete them.")
    # The older version prepares these again whenever HR looks.
    op.execute(sa.delete(items).where(new))
    _allow(_KINDS)
