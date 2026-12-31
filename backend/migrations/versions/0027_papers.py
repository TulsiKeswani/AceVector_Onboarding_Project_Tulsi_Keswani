"""How long joining papers are kept, and that the joiner read how they are used"""

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "company_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("keep_papers_days", sa.Integer(), nullable=False, server_default="90"),
        sa.Column(
            "papers_changed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("id = 1", name=op.f("ck_company_settings_one_row")),
        sa.CheckConstraint(
            "keep_papers_days IN (30, 90, 180)", name=op.f("ck_company_settings_keep_papers_days")
        ),
    )
    op.execute("INSERT INTO company_settings (id) VALUES (1)")
    op.add_column(
        "onboarding_assignments", sa.Column("papers_notice_at", sa.DateTime(timezone=True))
    )
    op.add_column("onboarding_assignments", sa.Column("keep_papers_until", sa.Date()))
    op.add_column("joiner_documents", sa.Column("deleted_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("joiner_documents", "deleted_at")
    op.drop_column("onboarding_assignments", "keep_papers_until")
    op.drop_column("onboarding_assignments", "papers_notice_at")
    op.drop_table("company_settings")
