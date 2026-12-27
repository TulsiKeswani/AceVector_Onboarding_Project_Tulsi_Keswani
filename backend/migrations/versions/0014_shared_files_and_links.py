"""files and links a manager shares with a joiner; the one link per step moves into them"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "shared_items",
        sa.Column("assignment_id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid()),
        sa.Column("shared_by", sa.Uuid(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum("link", "file", name="kind", native_enum=False, length=32),
            nullable=False,
        ),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("url", sa.String(2048)),
        sa.Column("storage_key", sa.String(200)),
        sa.Column("file_name", sa.String(200)),
        sa.Column("content_type", sa.String(100)),
        sa.Column("size_bytes", sa.Integer()),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("kind IN ('link', 'file')", name=op.f("ck_shared_items_kind")),
        sa.CheckConstraint(
            "(kind = 'link') = (url IS NOT NULL) AND (url IS NULL OR url ~* '^https?://')",
            name=op.f("ck_shared_items_link_has_address"),
        ),
        sa.CheckConstraint(
            "(kind = 'file') = (storage_key IS NOT NULL AND file_name IS NOT NULL"
            " AND content_type IS NOT NULL AND size_bytes IS NOT NULL)",
            name=op.f("ck_shared_items_file_is_complete"),
        ),
        sa.ForeignKeyConstraint(
            ["assignment_id"],
            ["onboarding_assignments.id"],
            name=op.f("fk_shared_items_assignment_id_onboarding_assignments"),
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["task_instances.id"],
            name=op.f("fk_shared_items_task_id_task_instances"),
        ),
        sa.ForeignKeyConstraint(
            ["shared_by"], ["users.id"], name=op.f("fk_shared_items_shared_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shared_items")),
        sa.UniqueConstraint("storage_key", name=op.f("uq_shared_items_storage_key")),
    )
    op.create_index(op.f("ix_shared_items_assignment_id"), "shared_items", ["assignment_id"])
    op.create_index(op.f("ix_shared_items_task_id"), "shared_items", ["task_id"])
    op.execute(
        "INSERT INTO shared_items (id, assignment_id, task_id, shared_by, kind, title, url)"
        " SELECT gen_random_uuid(), t.assignment_id, t.id, a.manager_id, 'link',"
        " left(d.title, 200), t.external_link"
        " FROM task_instances t JOIN onboarding_assignments a ON a.id = t.assignment_id"
        " JOIN template_tasks d ON d.id = t.template_task_id"
        " WHERE t.external_link IS NOT NULL"
    )
    op.drop_constraint(op.f("ck_task_instances_link_is_http"), "task_instances", type_="check")
    op.drop_column("task_instances", "external_link")


def downgrade() -> None:
    connection = op.get_bind()
    # A step had room for one link, and nothing else.
    extra = (
        "SELECT count(*) - count(DISTINCT task_id) FILTER (WHERE kind = 'link') FROM shared_items"
    )
    if connection.scalar(sa.text(extra)):
        raise RuntimeError("Files or more than one link are shared. Going back would lose them.")
    op.add_column("task_instances", sa.Column("external_link", sa.String(2048)))
    op.execute(
        "UPDATE task_instances t SET external_link = s.url FROM shared_items s"
        " WHERE s.task_id = t.id"
    )
    op.create_check_constraint(
        op.f("ck_task_instances_link_is_http"),
        "task_instances",
        "external_link IS NULL OR external_link ~* '^https?://'",
    )
    op.drop_table("shared_items")
