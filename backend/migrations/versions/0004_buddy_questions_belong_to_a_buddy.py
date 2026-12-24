"""buddy questions belong to a buddy"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("buddy_questions", sa.Column("buddy_id", sa.Uuid(), nullable=True))
    op.execute(
        "UPDATE buddy_questions SET buddy_id = a.buddy_id FROM onboarding_assignments a "
        "WHERE a.id = buddy_questions.assignment_id"
    )
    op.alter_column("buddy_questions", "buddy_id", nullable=False)
    op.create_index(op.f("ix_buddy_questions_buddy_id"), "buddy_questions", ["buddy_id"])
    op.create_foreign_key(
        op.f("fk_buddy_questions_buddy_id"), "buddy_questions", "users", ["buddy_id"], ["id"]
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_buddy_questions_buddy_id"), "buddy_questions", type_="foreignkey")
    op.drop_index(op.f("ix_buddy_questions_buddy_id"), table_name="buddy_questions")
    op.drop_column("buddy_questions", "buddy_id")
