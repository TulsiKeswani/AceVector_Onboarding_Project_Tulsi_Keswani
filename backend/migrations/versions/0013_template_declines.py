"""managers can tell HR why they cannot write a plan"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

CHECK = "ck_raci_templates_status"
BEFORE = ("draft", "with_manager", "returned", "published")


def _allow(statuses: tuple[str, ...]) -> None:
    op.drop_constraint(op.f(CHECK), "raci_templates", type_="check")
    listed = ", ".join(f"'{s}'" for s in statuses)
    op.create_check_constraint(op.f(CHECK), "raci_templates", f"status IN ({listed})")


def upgrade() -> None:
    _allow((*BEFORE, "declined"))
    op.create_table(
        "template_declines",
        sa.Column("template_id", sa.Uuid(), nullable=False),
        sa.Column("manager_id", sa.Uuid(), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["manager_id"], ["users.id"], name=op.f("fk_template_declines_manager_id")
        ),
        sa.ForeignKeyConstraint(
            ["template_id"],
            ["raci_templates.id"],
            name=op.f("fk_template_declines_template_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_template_declines")),
    )
    op.create_index(op.f("ix_template_declines_template_id"), "template_declines", ["template_id"])


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM template_declines")):
        raise RuntimeError("Managers have told HR why they cannot write a plan. Keep their notes.")
    op.drop_index(op.f("ix_template_declines_template_id"), table_name="template_declines")
    op.drop_table("template_declines")
    _allow(BEFORE)
