"""private notes on 1:1s, and private check-ins no longer raise alerts"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("support_interventions", sa.Column("private_note", sa.String(2000)))
    op.create_check_constraint(
        op.f("ck_support_interventions_note_is_for_one_on_ones"),
        "support_interventions",
        "private_note IS NULL OR type = 'one_on_one'",
    )
    # Managers can no longer read private check-ins, so an alert based only on one has no reason.
    op.execute(
        """
        UPDATE risk_alerts a
        SET status = 'resolved', resolved_at = now(),
            resolution_note = 'Closed because private check-ins no longer raise alerts.'
        WHERE a.status <> 'resolved' AND jsonb_array_length(a.signals) = 1
          AND a.signals -> 0 ->> 'code' = 'pulse_low'
          AND EXISTS (
              SELECT 1 FROM pulse_surveys s
              WHERE s.id::text = a.signals -> 0 -> 'evidence_ids' ->> 0
                AND s.visibility = 'private'
          )
        """
    )


def downgrade() -> None:
    connection = op.get_bind()
    written = "SELECT count(*) FROM support_interventions WHERE private_note IS NOT NULL"
    if connection.scalar(sa.text(written)):
        raise RuntimeError("Managers have written 1:1 notes. Going back would delete them.")
    op.drop_constraint(
        op.f("ck_support_interventions_note_is_for_one_on_ones"),
        "support_interventions",
        type_="check",
    )
    op.drop_column("support_interventions", "private_note")
