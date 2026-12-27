"""a call that HR plans with a joiner, which their manager is never shown"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hr_calls",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("assignment_id", sa.Uuid(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("topic", sa.String(500), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("place", sa.String(500), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('planned', 'done', 'cancelled')", name=op.f("ck_hr_calls_status")
        ),
        sa.ForeignKeyConstraint(
            ["assignment_id"],
            ["onboarding_assignments.id"],
            name=op.f("fk_hr_calls_assignment_id_onboarding_assignments"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_hr_calls_created_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hr_calls")),
    )
    op.create_index(op.f("ix_hr_calls_assignment_id"), "hr_calls", ["assignment_id"])
    op.create_index(
        "uq_hr_calls_planned",
        "hr_calls",
        ["assignment_id"],
        unique=True,
        postgresql_where=sa.text("status = 'planned'"),
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM hr_calls")):
        raise RuntimeError("HR has planned calls. Going back would delete them.")
    op.drop_table("hr_calls")
