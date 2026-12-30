"""how each HR person arranged their Home page"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("home_layout", postgresql.JSONB(none_as_null=True)))


def downgrade() -> None:
    op.drop_column("users", "home_layout")
