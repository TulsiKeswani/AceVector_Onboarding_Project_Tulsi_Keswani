"""One reminder email a day, off until HR turns it on"""

import sqlalchemy as sa
from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "company_settings",
        sa.Column("daily_emails", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "daily_emails",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
    )


def downgrade() -> None:
    op.drop_table("daily_emails")
    op.drop_column("company_settings", "daily_emails")
