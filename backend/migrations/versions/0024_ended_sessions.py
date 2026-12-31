"""signing out ends a sign-in on the server, and a new password ends the earlier ones"""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ended_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )
    op.add_column("users", sa.Column("password_set_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("users", "password_set_at")
    op.drop_table("ended_sessions")
