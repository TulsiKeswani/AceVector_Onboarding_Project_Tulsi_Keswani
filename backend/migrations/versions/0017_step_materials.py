"""what a step gives the joiner is decided in the plan, with who gives it"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "template_tasks",
        sa.Column(
            "materials",
            postgresql.JSONB(),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.execute(
        "UPDATE template_tasks SET materials ="
        """ '[{"title": "Link for this step", "given_by": "manager"}]'::jsonb"""
        " WHERE is_dynamic_slot"
    )
    op.drop_column("template_tasks", "is_dynamic_slot")
    op.add_column("shared_items", sa.Column("answers", sa.String(100)))
    op.create_table(
        "template_files",
        sa.Column("template_id", sa.Uuid(), nullable=False),
        sa.Column("storage_key", sa.String(200), nullable=False),
        sa.Column("file_name", sa.String(200), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["template_id"],
            ["raci_templates.id"],
            name=op.f("fk_template_files_template_id_raci_templates"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_template_files")),
        sa.UniqueConstraint("storage_key", name=op.f("uq_template_files_storage_key")),
    )
    op.create_index(op.f("ix_template_files_template_id"), "template_files", ["template_id"])


def downgrade() -> None:
    op.drop_table("template_files")
    op.drop_column("shared_items", "answers")
    op.add_column(
        "template_tasks",
        sa.Column("is_dynamic_slot", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.execute(
        "UPDATE template_tasks SET is_dynamic_slot = true"
        """ WHERE materials @> '[{"given_by": "manager"}]'::jsonb"""
    )
    op.alter_column("template_tasks", "is_dynamic_slot", server_default=None)
    op.drop_column("template_tasks", "materials")
