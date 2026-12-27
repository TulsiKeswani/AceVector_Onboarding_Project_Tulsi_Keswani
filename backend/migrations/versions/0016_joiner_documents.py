"""papers a step asks the joiner for, and the files they upload"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "template_tasks",
        sa.Column(
            "documents",
            postgresql.JSONB(),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.create_table(
        "joiner_documents",
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(100)),
        sa.Column("storage_key", sa.String(200), nullable=False),
        sa.Column("file_name", sa.String(200), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["task_instances.id"],
            name=op.f("fk_joiner_documents_task_id_task_instances"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_joiner_documents")),
        sa.UniqueConstraint("storage_key", name=op.f("uq_joiner_documents_storage_key")),
    )
    op.create_index(op.f("ix_joiner_documents_task_id"), "joiner_documents", ["task_id"])
    # The step already told joiners to upload these, but had no place for them.
    op.execute(
        "UPDATE template_tasks SET requires_review = true, documents ="
        """ '["Identity proof", "Address proof", "Education certificates"]'::jsonb"""
        " WHERE key = 'joining_documentation' AND responsible = 'joiner' AND accountable = 'hr'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE template_tasks SET requires_review = false"
        " WHERE key = 'joining_documentation' AND documents <> '[]'::jsonb"
    )
    op.drop_table("joiner_documents")
    op.drop_column("template_tasks", "documents")
