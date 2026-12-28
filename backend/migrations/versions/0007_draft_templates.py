"""draft templates, handing one to a manager, and smaller parts inside a step"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Every template that exists today is already in use.
    op.add_column(
        "raci_templates",
        sa.Column(
            "status",
            sa.Enum(
                "draft",
                "with_manager",
                "returned",
                "published",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="published",
            nullable=False,
        ),
    )
    op.add_column("raci_templates", sa.Column("brief", sa.String(length=500), nullable=True))
    op.add_column("raci_templates", sa.Column("note", sa.String(length=500), nullable=True))
    op.add_column("raci_templates", sa.Column("department_id", sa.Uuid(), nullable=True))
    op.add_column("raci_templates", sa.Column("manager_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_raci_templates_department_id"),
        "raci_templates",
        "departments",
        ["department_id"],
        ["id"],
    )
    op.create_foreign_key(
        op.f("fk_raci_templates_manager_id"), "raci_templates", "users", ["manager_id"], ["id"]
    )
    op.create_index(op.f("ix_raci_templates_manager_id"), "raci_templates", ["manager_id"])
    op.create_index(
        "uq_raci_templates_role", "raci_templates", [sa.text("lower(designation)")], unique=True
    )
    op.create_check_constraint(
        op.f("ck_raci_templates_manager_is_named"),
        "raci_templates",
        "status <> 'with_manager' OR manager_id IS NOT NULL",
    )
    op.add_column(
        "template_tasks",
        sa.Column(
            "steps", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
    )


def downgrade() -> None:
    # The old layout has no drafts, so an unfinished plan would become usable.
    op.execute(
        """
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM raci_templates WHERE status <> 'published') THEN
                RAISE EXCEPTION 'Draft templates exist; publish or discard them first.';
            END IF;
        END $$
        """
    )
    op.drop_column("template_tasks", "steps")
    op.drop_constraint(op.f("ck_raci_templates_manager_is_named"), "raci_templates", type_="check")
    op.drop_index("uq_raci_templates_role", table_name="raci_templates")
    op.drop_index(op.f("ix_raci_templates_manager_id"), table_name="raci_templates")
    for column in ("manager_id", "department_id", "note", "brief", "status"):
        op.drop_column("raci_templates", column)
