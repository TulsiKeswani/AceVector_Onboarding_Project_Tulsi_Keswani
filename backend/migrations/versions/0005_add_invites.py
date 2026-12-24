"""add invites"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("invite_hash", sa.String(length=64), nullable=True))
    op.add_column(
        "users", sa.Column("invite_expires_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_unique_constraint(op.f("uq_users_invite_hash"), "users", ["invite_hash"])


def downgrade() -> None:
    op.drop_constraint(op.f("uq_users_invite_hash"), "users", type_="unique")
    op.drop_column("users", "invite_expires_at")
    op.drop_column("users", "invite_hash")
