"""Check-ins can be shared without a name. Earlier private ones stay private"""

from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None

NAME = op.f("ck_pulse_surveys_visibility")
BEFORE = "'private', 'share_with_hr', 'hr_confidential_skip_manager'"


def upgrade() -> None:
    op.drop_constraint(NAME, "pulse_surveys", type_="check")
    op.create_check_constraint(NAME, "pulse_surveys", f"visibility IN ({BEFORE}, 'anonymous')")


def downgrade() -> None:
    # The earlier version has no such choice. Private is the one that shows the least.
    op.execute("UPDATE pulse_surveys SET visibility = 'private' WHERE visibility = 'anonymous'")
    op.drop_constraint(NAME, "pulse_surveys", type_="check")
    op.create_check_constraint(NAME, "pulse_surveys", f"visibility IN ({BEFORE})")
