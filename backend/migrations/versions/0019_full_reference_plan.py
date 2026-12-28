"""the two activities that were part of other steps become steps of their own

Every plan gets them for people who join from now on. Plans already running stay as they are.
"""

import json
import uuid

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

# The wording is written out here, so this always does the same, whatever the catalog says later.
DIRECTORY = {
    "key": "support_directory",
    "title": "Employee Support Directory",
    "summary": "Learn who to contact for HR, Admin, payroll and IT help.",
    "due_day": 1,
    "needs_session": False,
}
COHORT = {
    "key": "week4_cohort",
    "title": "Week-4 Cohort: CEO & Unscripted",
    "summary": "Meet the CEO and the other new joiners in an open conversation,"
    " and share how your first weeks went.",
    "due_day": 26,
    "needs_session": True,
}
ESSENTIALS = "Finish your joining formalities and learn who to contact for HR, Admin and IT help."
SKIP_LEVEL = "Your manager arranges a two-way talk about your role and growth."
SESSION = " Includes the leadership session."

COPIED = (
    "template_id, key, position, title, steps, phase, responsible, accountable, consulted,"
    " informed, due_day, requires_review, is_compliance, materials, documents, needs_session,"
    " survey_checkpoint"
)


def _new_wording(key: str, summary: str) -> str | None:
    """Only for steps that still have the first wording. What HR wrote is never replaced."""
    if key == "joining_essentials" and summary == ESSENTIALS:
        return "Complete your joining formalities and settle in on your first day."
    if key == "skip_level" and summary == SKIP_LEVEL:
        return (
            "Your manager arranges a two-way talk with you and their own manager"
            " about your role and growth."
        )
    if key == "business_overview" and summary.endswith(SESSION):
        return summary.removesuffix(SESSION)
    return None


def _reword(db: sa.Connection, template_id: uuid.UUID) -> int:
    steps = db.execute(
        sa.text(
            "SELECT id, key, summary FROM template_tasks"
            " WHERE template_id = :template AND retired_at IS NULL"
        ),
        {"template": template_id},
    ).all()
    changed = 0
    for step in steps:
        summary = _new_wording(step.key, step.summary)
        if summary is None:
            continue
        old = {"old": step.id}
        db.execute(sa.text("UPDATE template_tasks SET retired_at = now() WHERE id = :old"), old)
        # The directory now has its own step, so it is no longer read here.
        resource = "NULL" if step.key == "joining_essentials" else "resource_id"
        db.execute(
            sa.text(
                f"INSERT INTO template_tasks (id, summary, resource_id, {COPIED})"  # noqa: S608
                f" SELECT :id, :summary, {resource}, {COPIED} FROM template_tasks WHERE id = :old"
            ),
            old | {"id": uuid.uuid4(), "summary": summary},
        )
        changed += 1
    return changed


def _add(db: sa.Connection, template_id: uuid.UUID, step: dict[str, object]) -> int:
    place = {"template": template_id, "due_day": step["due_day"]}
    taken = db.scalar(
        sa.text(
            "SELECT count(*) FROM template_tasks WHERE template_id = :template"
            " AND retired_at IS NULL AND (key = :key OR lower(title) = lower(:title))"
        ),
        place | {"key": step["key"], "title": step["title"]},
    )
    if taken:
        return 0
    # After the last step due by then. The directory follows the first step of day 1.
    before = "key = 'joining_essentials'" if not step["needs_session"] else "due_day <= :due_day"
    position = db.scalar(
        sa.text(
            "SELECT max(position) + 1 FROM template_tasks WHERE template_id = :template"  # noqa: S608
            f" AND retired_at IS NULL AND {before}"
        ),
        place,
    )
    if position is None:
        return 0
    # Older versions move too, so running plans keep their order.
    db.execute(
        sa.text(
            "UPDATE template_tasks SET position = position + 1"
            " WHERE template_id = :template AND position >= :position"
        ),
        place | {"position": position},
    )
    db.execute(
        sa.text(
            "INSERT INTO template_tasks (id, template_id, resource_id, key, position, title,"
            " summary, phase, responsible, accountable, consulted, informed, due_day,"
            " requires_review, is_compliance, needs_session)"
            " VALUES (:id, :template,"
            " (SELECT id FROM resources WHERE key = :key AND template_id IS NULL),"
            " :key, :position, :title, :summary, 'onboarding', 'joiner', 'hr',"
            " '[]'::jsonb, '[\"manager\"]'::jsonb, :due_day, false, false, :needs_session)"
        ),
        step | place | {"id": uuid.uuid4(), "position": position},
    )
    return 1


def bring_up_to_date(db: sa.Connection) -> None:
    # Only plans that begin with the company's steps. An empty database has none yet.
    plans = db.scalars(
        sa.text(
            "SELECT template_id FROM template_tasks"
            " WHERE key = 'joining_essentials' AND retired_at IS NULL"
        )
    ).all()
    for template_id in plans:
        after = {
            "added": sum(_add(db, template_id, step) for step in (DIRECTORY, COHORT)),
            "reworded": _reword(db, template_id),
        }
        if any(after.values()):
            db.execute(
                sa.text(
                    "INSERT INTO audit_logs (id, actor_role, entity_type, entity_id, action, after)"
                    " VALUES (:id, 'system', 'template', :template, 'full_plan',"
                    " cast(:after AS jsonb))"
                ),
                {"id": uuid.uuid4(), "template": template_id, "after": json.dumps(after)},
            )


def upgrade() -> None:
    bring_up_to_date(op.get_bind())


def downgrade() -> None:
    """The steps stay. Joiners may already have them, and older code can show them."""
