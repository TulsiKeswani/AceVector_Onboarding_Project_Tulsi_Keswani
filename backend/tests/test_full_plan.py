"""Older plans get the two steps they were missing, and nothing that is already running changes."""

import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import select, text

from app.models import AuditLog, RaciTemplate, TaskInstance, TemplateTask
from app.services.catalog import load_catalog, tasks_for
from app.services.templates import current_tasks

NEW = ("support_directory", "week4_cohort")
FIELDS = (
    "key title summary phase responsible accountable consulted informed due_day needs_session"
    " requires_review is_compliance documents steps resource_id"
).split()


@pytest.fixture
def migration():
    path = Path(__file__).parents[1] / "migrations/versions/0019_full_reference_plan.py"
    spec = importlib.util.spec_from_file_location("full_reference_plan", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def plan(session):
    return session.scalar(select(RaciTemplate).where(RaciTemplate.key == "software_engineer"))


def _state(session, plan):
    session.expire_all()
    return [[getattr(t, f) for f in FIELDS] for t in current_tasks(session, plan)]


@pytest.fixture
def before_the_change(session, plan, migration):
    """The plan as it was saved when it had 20 steps."""
    steps = {t.key: t for t in current_tasks(session, plan)}
    directory = steps["support_directory"].resource_id
    for key in NEW:
        # Under another name, as the sample joiners still have them.
        steps[key].key, steps[key].title = f"old_{key}", f"Old {key}"
        session.flush()
        session.execute(
            text("UPDATE template_tasks SET retired_at = now() WHERE id = :id"),
            {"id": steps[key].id},
        )
    steps["joining_essentials"].summary = migration.ESSENTIALS
    steps["joining_essentials"].resource_id = directory
    steps["skip_level"].summary = migration.SKIP_LEVEL
    steps["business_overview"].summary += migration.SESSION
    session.flush()


def test_an_older_plan_ends_up_like_a_new_one(session, plan, before_the_change, migration):
    assert len(_state(session, plan)) == 20
    migration.bring_up_to_date(session.connection())
    wanted = tasks_for(
        next(t for t in load_catalog().templates if t.key == plan.key),
        load_catalog().shared_tasks,
    )
    now = current_tasks(session, plan)
    assert [(t.key, t.title, t.summary, t.due_day) for t in now] == [
        (t.key, t.title, t.summary, t.due_day) for t in wanted
    ]
    other = session.scalar(select(RaciTemplate).where(RaciTemplate.key == "product_engineer"))
    same = [row for row in _state(session, other) if row[0] in {*NEW, "joining_essentials"}]
    assert [row for row in _state(session, plan) if row[0] in {*NEW, "joining_essentials"}] == same


def test_doing_it_again_changes_nothing(session, plan, before_the_change, migration):
    migration.bring_up_to_date(session.connection())
    first = _state(session, plan)
    migration.bring_up_to_date(session.connection())
    assert _state(session, plan) == first
    entries = session.scalars(select(AuditLog).where(AuditLog.action == "full_plan")).all()
    assert [(e.entity_id, e.after) for e in entries] == [(plan.id, {"added": 2, "reworded": 3})]


def test_a_running_plan_keeps_its_steps(session, plan, before_the_change, migration, assignment):
    mine = assignment("Aarav Mehta")

    def steps():
        session.expire_all()
        query = (
            select(TemplateTask.title, TemplateTask.summary)
            .join(TaskInstance, TaskInstance.template_task_id == TemplateTask.id)
            .where(TaskInstance.assignment_id == mine.id)
            .order_by(TemplateTask.position)
        )
        return session.execute(query).all()

    before = steps()
    migration.bring_up_to_date(session.connection())
    assert steps() == before


def test_wording_that_hr_wrote_is_kept(session, plan, before_the_change, migration):
    skip = next(t for t in current_tasks(session, plan) if t.key == "skip_level")
    skip.summary = "Lunch with the director."
    session.flush()
    migration.bring_up_to_date(session.connection())
    session.expire_all()
    skip = next(t for t in current_tasks(session, plan) if t.key == "skip_level")
    assert skip.summary == "Lunch with the director."


def test_a_plan_with_its_own_step_of_that_name_does_not_get_a_second(
    session, plan, before_the_change, migration
):
    own = next(t for t in current_tasks(session, plan) if t.key == "job_training")
    own.title = "WEEK-4 cohort: ceo & unscripted"
    session.flush()
    migration.bring_up_to_date(session.connection())
    assert [r[0] for r in _state(session, plan) if r[0] in NEW] == ["support_directory"]
