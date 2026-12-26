"""photos of joiners"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "photos",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_photos")),
    )
    op.add_column("users", sa.Column("photo_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(op.f("fk_users_photo_id"), "users", "photos", ["photo_id"], ["id"])
    op.create_unique_constraint(op.f("uq_users_photo_id"), "users", ["photo_id"])


def downgrade() -> None:
    op.drop_column("users", "photo_id")
    op.drop_table("photos")
