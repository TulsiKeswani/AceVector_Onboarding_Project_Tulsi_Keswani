"""A call HR plans with a joiner: who may plan it, what is refused, and that managers never know."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models import AuditLog, BuddyCall, HrCall, SupportIntervention
from app.models.enums import CallStatus, InterventionStatus

JOINER, MANAGER, HR = "Sneha Iyer", "Ananya Sharma", "Meera Nair"
TOPIC = "SECRET topic of our talk"


@pytest.fixture
def joiner(assignment, session):
    """Sneha with nothing planned."""
    found = assignment(JOINER)
    for task in found.tasks:
        task.session_at = task.session_place = None
    session.query(SupportIntervention).update({"status": InterventionStatus.COMPLETED})
    session.query(BuddyCall).update({"status": CallStatus.DECLINED})
    session.commit()
    return found


def _body(**ahead):
    starts_at = datetime.now(UTC) + timedelta(**(ahead or {"days": 1}))
    return {"topic": TOPIC, "starts_at": starts_at.isoformat(), "place": "Room 4"}


def _plan(browser, joiner, who=HR, **ahead):
    return browser(who).change(f"/hr/joiners/{joiner.id}/calls", _body(**ahead))


def _held(session, joiner):
    """The planned call's time has passed."""
    call = session.scalars(select(HrCall).where(HrCall.assignment_id == joiner.id)).one()
    call.starts_at = datetime.now(UTC) - timedelta(minutes=5)
    session.commit()
    return call


def _meetings(browser):
    return browser(JOINER).data("/me/journey")["meetings"]


def _news(browser):
    return [n["title"] for n in browser(JOINER).data("/me/new") if n["section"] == "hr"]


def _need(browser):
    needs = browser(HR).data("/hr/today")["needs"]
    return next((n for n in needs if n["kind"] == "call"), None)


def test_the_joiner_sees_the_call_and_who_planned_it(browser, joiner):
    assert _plan(browser, joiner).status_code == 200
    (call,) = _meetings(browser)
    assert (call["title"], call["about"], call["place"]) == (f"Call with {HR}", TOPIC, "Room 4")
    assert (call["kind"], call["planned_by_role"]) == ("hr_call", "hr")
    assert "HR planned a call with you" in _news(browser)
    assert browser(HR).data(f"/hr/joiners/{joiner.id}")["call"]["topic"] == TOPIC


@pytest.mark.parametrize("who", [JOINER, MANAGER, "Isha Menon"])
def test_only_hr_can_plan_or_change_a_call(browser, joiner, who):
    assert _plan(browser, joiner, who).status_code == 403
    call_id = _plan(browser, joiner).json()["data"]["id"]
    for action in ("", "/complete", "/cancel"):
        body = None if action else _body()
        assert browser(who).change(f"/hr/calls/{call_id}{action}", body).status_code == 403


def test_nothing_a_manager_can_open_mentions_the_call(browser, joiner):
    call_id = _plan(browser, joiner, hours=2).json()["data"]["id"]
    manager = browser(MANAGER)
    paths = (
        f"/manager/joiners/{joiner.id}",
        "/manager/joiners",
        "/manager/overview",
        "/manager/actions?limit=100",
        "/manager/alerts",
        "/manager/notes",
    )
    read = 0
    for path in paths:
        reply = manager.get(f"/api{path}")
        read += reply.status_code == 200
        for word in (TOPIC, call_id, "hr_call", "Call with HR"):
            assert word not in reply.text, path
    assert read == len(paths)


def test_the_log_keeps_that_it_happened_but_not_the_topic(browser, session, joiner):
    call_id = _plan(browser, joiner).json()["data"]["id"]
    browser(HR).change(f"/hr/calls/{call_id}", _body(days=2))
    browser(HR).change(f"/hr/calls/{call_id}/cancel")
    logs = session.scalars(select(AuditLog).where(AuditLog.entity_id == call_id)).all()
    assert {log.action for log in logs} == {"plan", "move", "cancel"}
    assert TOPIC not in str([(log.before, log.after, log.reason) for log in logs])
    history = browser(HR).data(f"/hr/joiners/{joiner.id}")["history"]
    assert sum(event["task_title"] == "Call with HR" for event in history) == 3


def test_times_that_cannot_work_are_refused(browser, joiner):
    assert _plan(browser, joiner, hours=-1).status_code in {400, 422}
    path = f"/manager/joiners/{joiner.id}/support"
    when = (datetime.now(UTC) + timedelta(days=1, minutes=10)).isoformat()
    offer = {"type": "one_on_one", "message": "Talk", "scheduled_at": when}
    assert browser(MANAGER).change(path, offer).status_code == 200
    assert _plan(browser, joiner).status_code == 409
    assert _plan(browser, joiner, days=1, hours=2).status_code == 200
    # One at a time, so nobody is left with two versions of the same call.
    assert _plan(browser, joiner, days=5).status_code == 409


def test_a_call_can_be_moved_a_little_and_the_joiner_is_told(browser, joiner):
    call_id = _plan(browser, joiner).json()["data"]["id"]
    browser(JOINER).post("/api/me/seen/hr")
    assert browser(HR).change(f"/hr/calls/{call_id}", _body(days=1, minutes=5)).status_code == 200
    assert "Your call with HR was changed" in _news(browser)


def test_a_cancelled_call_goes_away_and_the_joiner_is_told(browser, joiner):
    call_id = _plan(browser, joiner).json()["data"]["id"]
    browser(JOINER).post("/api/me/seen/hr")
    assert browser(HR).change(f"/hr/calls/{call_id}/cancel").status_code == 200
    assert _meetings(browser) == []
    assert "Your call with HR was cancelled" in _news(browser)
    assert browser(HR).change(f"/hr/calls/{call_id}/cancel").status_code == 409
    assert _plan(browser, joiner).status_code == 200


def test_a_call_is_done_only_after_its_time(browser, session, joiner):
    call_id = _plan(browser, joiner, hours=1).json()["data"]["id"]
    done = f"/hr/calls/{call_id}/complete"
    assert browser(HR).change(done).status_code in {400, 422}
    _held(session, joiner)
    need = _need(browser)
    assert need["title"] == "Did your call take place?"
    assert TOPIC not in str(need)
    assert browser(HR).change(done).status_code == 200
    assert _need(browser) is None
    assert browser(HR).data(f"/hr/joiners/{joiner.id}")["call"] is None


def test_an_escalation_shows_the_call_that_is_planned(browser, joiner):
    message = {"message": "Please call me"}
    assert browser(JOINER).change("/me/hr-messages", message).status_code == 200
    path = "/hr/escalations?kind=joiner_message&limit=100"

    def shown():
        items = browser(HR).data(path)
        return next(i["call"] for i in items if i["joiner_name"] == JOINER)

    assert shown() is None
    _plan(browser, joiner)
    assert shown()["topic"] == TOPIC
