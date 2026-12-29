"""documents that HR adds once for the joiners of every role"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    now = sa.func.now()
    op.create_table(
        "company_documents",
        sa.Column("title", sa.String(100), nullable=False),
        sa.Column("step_key", sa.String(64)),
        sa.Column("url", sa.String(2048)),
        sa.Column("storage_key", sa.String(200)),
        sa.Column("file_name", sa.String(200)),
        sa.Column("content_type", sa.String(100)),
        sa.Column("size_bytes", sa.Integer()),
        sa.Column("changed_by", sa.Uuid(), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.CheckConstraint(
            "(url IS NULL) <> (storage_key IS NULL)",
            name=op.f("ck_company_documents_link_or_file"),
        ),
        sa.CheckConstraint(
            "storage_key IS NULL OR (file_name IS NOT NULL AND content_type IS NOT NULL"
            " AND size_bytes IS NOT NULL)",
            name=op.f("ck_company_documents_file_has_details"),
        ),
        sa.ForeignKeyConstraint(
            ["changed_by"], ["users.id"], name=op.f("fk_company_documents_changed_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_company_documents")),
        sa.UniqueConstraint("storage_key", name=op.f("uq_company_documents_storage_key")),
    )
    op.create_index(
        "uq_company_documents_title", "company_documents", [sa.text("lower(title)")], unique=True
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM company_documents")):
        raise RuntimeError("HR has added company documents. Going back would delete them.")
    op.drop_table("company_documents")
