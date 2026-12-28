"""Links are asked for on time without anyone having to remember."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.models import AuditLog
from app.models.enums import TaskStatus

GIVES = {"title": "Code repository", "given_by": "manager"}
LINK = "https://example.com/team/repository"


@pytest.fixture
def shadowing(session, task, settings):
    """A step that needs a link, due in the given number of days. Nobody has asked for it."""

    def due_in(days, **changes):
        step = task("Kabir Malhotra", "role_shadowing")
        step.due_date = settings.today() + timedelta(days=days)
        step.link_requested_at, step.shared = None, []
        for name, value in changes.items():
            setattr(step, name, value)
        session.commit()
        return step

    return due_in


def _links(browser):
    actions = browser("Vikram Singh").data("/manager/actions")
    return [a["title"] for a in actions if a["kind"] == "link"]


def _mine(browser, step):
    tasks = browser("Kabir Malhotra").data("/me/journey")["tasks"]
    return next(t for t in tasks if t["id"] == str(step.id))


def _urls(step):
    return [item["url"] for item in step["shared"]]


@pytest.mark.parametrize(("days", "asked"), [(4, False), (3, True), (0, True), (-5, True)])
def test_the_manager_is_asked_three_days_before(browser, shadowing, days, asked):
    step = shadowing(days)
    assert (step.definition.title in _links(browser)) is asked


def test_the_joiner_gets_the_link_on_the_step(browser, shadowing):
    step = shadowing(2)
    before = _mine(browser, step)  # Opening their own plan is enough to ask.
    assert (before["link_requested"], before["waiting_on"]) == (True, "manager")
    path = f"/tasks/{step.id}/attach_link"
    assert browser("Vikram Singh").change(path, {"link": LINK}).status_code == 200
    after = _mine(browser, step)
    assert (_urls(after), after["waiting_on"]) == ([LINK], "joiner")
    assert _links(browser) == []


def test_each_step_is_asked_for_once_and_recorded(browser, session, shadowing):
    step = shadowing(1)
    for _ in range(2):
        _links(browser)
        _mine(browser, step)
        browser("Meera Nair").data("/hr/overview")
    asked = select(AuditLog).where(AuditLog.entity_id == step.id, AuditLog.action == "request_link")
    log = session.scalars(asked).one()
    assert (log.actor_id, log.actor_role) == (None, "system")
    assert "automatically" in log.reason


def _requests(session, step):
    asked = (AuditLog.entity_id == step.id, AuditLog.action == "request_link")
    return session.scalar(select(func.count()).where(*asked))


def test_nobody_is_asked_about_a_finished_step(browser, session, shadowing):
    step = shadowing(1, status=TaskStatus.COMPLETED, completed_at=datetime.now(UTC))
    assert (_links(browser), _requests(session, step)) == ([], 0)


def test_nobody_is_asked_for_what_was_given_early(browser, session, shadowing):
    step = shadowing(9)
    body = {"links": [{"url": LINK}], "task_id": str(step.id)}
    path = f"/manager/joiners/{step.assignment_id}/links"
    assert browser("Vikram Singh").change(path, body).status_code == 200
    step.due_date -= timedelta(days=8)
    session.commit()
    assert (_links(browser), _requests(session, step)) == ([], 0)


def test_a_joiner_can_ask_for_a_link_on_any_of_their_own_steps(browser, assignment):
    step = next(
        t
        for t in assignment("Kabir Malhotra").tasks
        if t.definition.responsible == "joiner"
        and t.status != TaskStatus.COMPLETED
        and not (t.definition.materials or t.definition.is_compliance)
        and t.definition.survey_checkpoint is None
    )
    joiner, manager = browser("Kabir Malhotra"), browser("Vikram Singh")
    assert joiner.change(f"/tasks/{step.id}/request_link").status_code == 200
    assert step.definition.title in _links(browser)
    path = f"/tasks/{step.id}/attach_link"
    assert browser("Rahul Verma").change(path, {"link": LINK}).status_code == 403
    assert manager.change(path, {"link": LINK}).status_code == 200
    assert _urls(_mine(browser, step)) == [LINK]


@pytest.mark.parametrize("key", ["posh_pii_training", "survey_30", "kra_alignment"])
def test_other_steps_do_not_take_a_link(browser, task, key):
    step = task("Kabir Malhotra", key)
    path = f"/tasks/{step.id}/request_link"
    assert browser("Kabir Malhotra").change(path).status_code == 403


def test_a_plan_can_say_that_a_step_needs_a_link(browser):
    hr, key = browser("Meera Nair"), "/hr/templates/software_engineer"
    body = {
        "title": "Review a pull request",
        "summary": "Read one change and comment on it.",
        "due_day": 12,
        "responsible": "joiner",
        "accountable": "manager",
        "materials": [GIVES],
    }
    assert hr.change(f"{key}/tasks", body).status_code == 200

    def saved():
        return next(t for t in hr.data(key)["tasks"] if t["title"] == body["title"])

    assert [m["title"] for m in saved()["materials"]] == ["Code repository"]
    path = f"{key}/tasks/{saved()['id']}"
    assert hr.change(path, body | {"materials": []}).status_code == 200
    assert saved()["materials"] == []
    survey = next(t for t in hr.data(key)["tasks"] if t["survey_checkpoint"] == 30)
    wrong = {k: survey[k] for k in ("title", "summary", "responsible", "accountable")}
    wrong |= {"due_day": 31, "materials": [GIVES]}
    assert hr.change(f"{key}/tasks/{survey['id']}", wrong).status_code == 422
