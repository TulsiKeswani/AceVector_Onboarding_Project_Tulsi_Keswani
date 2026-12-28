"""who each message is for, so it only reaches the person a late step waits on"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

_PARTIES = ("joiner", "manager", "buddy", "hr", "it")
_OPEN = "status IN ('pending', 'sent') AND kind IN ('compliance_overdue', 'work_overdue')"


def _one_of(column: str) -> str:
    return f"{column} IN ({', '.join(repr(p) for p in _PARTIES)})"


def upgrade() -> None:
    op.add_column("escalations", sa.Column("send_to", sa.String(32)))
    op.add_column("escalations", sa.Column("sent_to", sa.Uuid()))
    # Until now a private message went to the joiner and every other one to the manager.
    op.execute(
        "UPDATE escalations SET send_to = CASE WHEN confidential THEN 'joiner' ELSE 'manager' END"
    )
    op.execute(
        "UPDATE escalations e SET sent_to = n.manager_id FROM hr_manager_notes n "
        "WHERE n.id = e.note_id"
    )
    op.execute(
        "UPDATE escalations e SET sent_to = a.employee_id FROM onboarding_assignments a "
        "WHERE a.id = e.assignment_id AND e.confidential AND e.sent_at IS NOT NULL"
    )
    op.alter_column("escalations", "send_to", nullable=False)
    op.create_check_constraint(op.f("ck_escalations_send_to"), "escalations", _one_of("send_to"))
    op.create_check_constraint(
        op.f("ck_escalations_confidential_goes_to_joiner"),
        "escalations",
        "NOT confidential OR send_to = 'joiner'",
    )
    op.create_foreign_key(
        op.f("fk_escalations_sent_to_users"), "escalations", "users", ["sent_to"], ["id"]
    )
    op.drop_index("uq_escalations_open_kind", table_name="escalations")
    op.create_index(
        "uq_escalations_open_kind",
        "escalations",
        ["assignment_id", "kind", "send_to"],
        unique=True,
        postgresql_where=sa.text(_OPEN),
    )

    op.add_column("task_instances", sa.Column("reminded_party", sa.String(32)))
    op.create_check_constraint(
        op.f("ck_task_instances_reminded_party"), "task_instances", _one_of("reminded_party")
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_task_instances_reminded_party"), "task_instances", type_="check")
    op.drop_column("task_instances", "reminded_party")
    op.drop_index("uq_escalations_open_kind", table_name="escalations")
    # The older table allows one open message of a kind for each joiner, so the newest stays open.
    op.execute(
        "UPDATE escalations e SET status = 'resolved' WHERE status IN ('pending', 'sent') "
        "AND kind IN ('compliance_overdue', 'work_overdue') AND EXISTS ("
        "SELECT 1 FROM escalations o WHERE o.assignment_id = e.assignment_id AND o.kind = e.kind "
        "AND o.status IN ('pending', 'sent') AND (o.created_at, o.id) > (e.created_at, e.id))"
    )
    op.create_index(
        "uq_escalations_open_kind",
        "escalations",
        ["assignment_id", "kind"],
        unique=True,
        postgresql_where=sa.text(_OPEN),
    )
    op.drop_constraint(op.f("fk_escalations_sent_to_users"), "escalations", type_="foreignkey")
    op.drop_constraint(
        op.f("ck_escalations_confidential_goes_to_joiner"), "escalations", type_="check"
    )
    op.drop_constraint(op.f("ck_escalations_send_to"), "escalations", type_="check")
    op.drop_column("escalations", "sent_to")
    op.drop_column("escalations", "send_to")
