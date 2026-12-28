"""hr candidates, check-in privacy, template versions and escalations"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def _choice(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


def upgrade() -> None:
    op.add_column("users", sa.Column("phone", sa.String(length=20), nullable=True))
    op.add_column("users", sa.Column("invite_sent_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "invite_status",
            _choice("invite_status", "not_sent", "sent", "failed"),
            server_default="not_sent",
            nullable=False,
        ),
    )

    # Answers given before this choice existed were promised to be private from HR.
    op.add_column(
        "pulse_surveys",
        sa.Column(
            "visibility",
            _choice("visibility", "private", "share_with_hr", "hr_confidential_skip_manager"),
            server_default="private",
            nullable=False,
        ),
    )
    op.add_column("task_instances", sa.Column("overdue_logged_for", sa.Date(), nullable=True))

    for name in ("consulted", "informed"):
        op.add_column(
            "template_tasks",
            sa.Column(
                name, postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
            ),
        )
    op.add_column(
        "template_tasks", sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True)
    )
    # The same starting point as catalog.py: the buddy advises on the joiner's role
    # work, and the joiner is told about what others do for them.
    op.execute(
        """
        UPDATE template_tasks SET
            consulted = CASE WHEN responsible = 'joiner' AND accountable = 'manager'
                THEN '["buddy"]'::jsonb ELSE '[]'::jsonb END,
            informed = CASE WHEN responsible = 'joiner' AND accountable = 'hr'
                THEN '["manager"]'::jsonb
                WHEN responsible = 'joiner' THEN '["hr"]'::jsonb
                ELSE '["joiner"]'::jsonb END
        """
    )
    op.drop_constraint(op.f("uq_template_tasks_template_id_key"), "template_tasks", type_="unique")
    op.drop_constraint(
        op.f("uq_template_tasks_template_id_position"), "template_tasks", type_="unique"
    )
    op.create_index(
        "uq_template_tasks_current_key",
        "template_tasks",
        ["template_id", "key"],
        unique=True,
        postgresql_where=sa.text("retired_at IS NULL"),
    )

    op.create_table(
        "escalations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("assignment_id", sa.Uuid(), nullable=False),
        sa.Column(
            "kind",
            _choice("kind", "compliance_overdue", "work_overdue", "low_check_in", "raised_by_hr"),
            nullable=False,
        ),
        sa.Column(
            "status",
            _choice("status", "pending", "sent", "resolved", "dismissed"),
            nullable=False,
        ),
        sa.Column("survey_id", sa.Uuid(), nullable=True),
        sa.Column("confidential", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("message", sa.String(length=2000), nullable=False),
        sa.Column("task_ids", postgresql.JSONB(), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution", sa.String(length=2000), nullable=True),
        sa.Column("note_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "NOT confidential OR note_id IS NULL",
            name=op.f("ck_escalations_confidential_has_no_note"),
        ),
        sa.ForeignKeyConstraint(
            ["assignment_id"],
            ["onboarding_assignments.id"],
            name=op.f("fk_escalations_assignment_id"),
        ),
        sa.ForeignKeyConstraint(
            ["survey_id"], ["pulse_surveys.id"], name=op.f("fk_escalations_survey_id")
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"], ["users.id"], name=op.f("fk_escalations_decided_by")
        ),
        sa.ForeignKeyConstraint(
            ["note_id"], ["hr_manager_notes.id"], name=op.f("fk_escalations_note_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_escalations")),
        sa.UniqueConstraint("survey_id", name=op.f("uq_escalations_survey_id")),
    )
    op.create_index(op.f("ix_escalations_assignment_id"), "escalations", ["assignment_id"])
    op.create_index("ix_escalations_status_created_at", "escalations", ["status", "created_at"])
    op.create_index(
        "uq_escalations_open_kind",
        "escalations",
        ["assignment_id", "kind"],
        unique=True,
        postgresql_where=sa.text(
            "status IN ('pending', 'sent') AND kind IN ('compliance_overdue', 'work_overdue')"
        ),
    )


def downgrade() -> None:
    # Going back would show confidential answers to managers, so they must be removed by hand.
    op.execute(
        """
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pulse_surveys
                       WHERE visibility = 'hr_confidential_skip_manager') THEN
                RAISE EXCEPTION 'Confidential check-ins exist; downgrading would reveal them.';
            END IF;
            IF EXISTS (SELECT 1 FROM template_tasks WHERE retired_at IS NOT NULL) THEN
                RAISE EXCEPTION 'Template tasks were edited; the old layout cannot hold them.';
            END IF;
        END $$
        """
    )
    op.drop_table("escalations")
    op.drop_index("uq_template_tasks_current_key", table_name="template_tasks")
    op.create_unique_constraint(
        op.f("uq_template_tasks_template_id_position"),
        "template_tasks",
        ["template_id", "position"],
    )
    op.create_unique_constraint(
        op.f("uq_template_tasks_template_id_key"), "template_tasks", ["template_id", "key"]
    )
    for table, column in (
        ("template_tasks", "retired_at"),
        ("template_tasks", "informed"),
        ("template_tasks", "consulted"),
        ("task_instances", "overdue_logged_for"),
        ("pulse_surveys", "visibility"),
        ("users", "invite_status"),
        ("users", "invite_sent_at"),
        ("users", "phone"),
    ):
        op.drop_column(table, column)
