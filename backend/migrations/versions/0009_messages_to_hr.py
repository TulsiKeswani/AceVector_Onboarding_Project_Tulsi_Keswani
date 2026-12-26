"""private messages from joiners to HR, and who sent each message"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

_KINDS = "'compliance_overdue', 'work_overdue', 'low_check_in', 'raised_by_hr'"


def _allow(kinds: str) -> None:
    name = op.f("ck_escalations_kind")
    op.drop_constraint(name, "escalations", type_="check")
    op.create_check_constraint(name, "escalations", f"kind IN ({kinds})")


def upgrade() -> None:
    _allow(f"{_KINDS}, 'joiner_message'")
    op.add_column("escalations", sa.Column("joiner_message", sa.String(2000), nullable=True))
    op.create_check_constraint(
        op.f("ck_escalations_joiner_message_is_confidential"),
        "escalations",
        "(kind = 'joiner_message') = (joiner_message IS NOT NULL) "
        "AND (joiner_message IS NULL OR confidential)",
    )
    op.add_column("escalations", sa.Column("sent_by", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_escalations_sent_by"), "escalations", "users", ["sent_by"], ["id"]
    )
    # Whoever approved it sent it. Later decisions replaced the name, but the note kept it.
    op.execute(
        "UPDATE escalations e SET sent_by = n.author_id FROM hr_manager_notes n "
        "WHERE n.id = e.note_id"
    )
    op.execute(
        "UPDATE escalations SET sent_by = decided_by WHERE status = 'sent' AND sent_by IS NULL"
    )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.scalar(sa.text("SELECT count(*) FROM escalations WHERE kind='joiner_message'")):
        raise RuntimeError("Joiners have written to HR. Going back would delete their messages.")
    op.drop_column("escalations", "sent_by")
    op.drop_constraint(
        op.f("ck_escalations_joiner_message_is_confidential"), "escalations", type_="check"
    )
    op.drop_column("escalations", "joiner_message")
    _allow(_KINDS)
