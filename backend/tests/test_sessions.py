"""Sessions get a time from whoever is accountable, and late work can be chased."""

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.models import AuditLog
from app.models.enums import TaskParty, TaskStatus
from app.services.progress import waiting_on

ROOM = "Meeting room 2"
JOINER, MANAGER, HR = "Sneha Iyer", "Ananya Sharma", "Meera Nair"
TRAINING = "posh_pii_training"


@pytest.fixture
def step(session, task, settings):
    """A step of Sneha's, due in the given number of days, with no time set."""

    def make(key=TRAINING, days=2, **changes):
        found = task(JOINER, key)
        found.due_date = settings.today() + timedelta(days=days)
        found.status, found.completed_at = TaskStatus.NOT_STARTED, None
        found.session_at = found.session_place = found.reminded_at = None
        for name, value in changes.items():
            setattr(found, name, value)
        session.commit()
        return found

    return make


def _in(**ahead):
    return (datetime.now(UTC) + timedelta(**ahead)).isoformat()


def _set(browser, who, step, when=None, place=ROOM):
    body = {"session_at": when or _in(days=1), "place": place}
    return browser(who).change(f"/tasks/{step.id}/set_session", body).status_code


def _hr_needs(browser, kind):
    needs = browser(HR).data("/hr/today")["needs"]
    return [n for n in needs if n["kind"] == kind and n["joiner_name"] == JOINER]


def _team_needs(browser, step):
    items = browser(MANAGER).data("/manager/actions?limit=100")
    return [i["kind"] for i in items if i["task_id"] == str(step.id)]


def _journey_task(browser, step):
    return next(t for t in browser(JOINER).data("/me/journey")["tasks"] if t["id"] == str(step.id))


@pytest.mark.parametrize(
    ("key", "allowed"),
    [
        (TRAINING, HR),
        ("workspace_setup", HR),
        ("job_training", MANAGER),
        ("meet_buddy_team", MANAGER),
    ],
)
def test_only_whoever_is_accountable_sets_the_time(browser, session, step, key, allowed):
    found = step(key)
    for who in {JOINER, MANAGER, HR, "Divya Rao", "Rahul Verma"} - {allowed}:
        assert _set(browser, who, found) == 403
    assert _set(browser, allowed, found) == 200
    session.refresh(found)
    assert found.session_place == ROOM


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"session_at": _in(days=1)},
        {"session_at": _in(days=1), "place": "  "},
        {"session_at": _in(hours=-1), "place": ROOM},
        {"session_at": _in(days=200), "place": ROOM},
        {"session_at": "2030-01-01T10:00:00", "place": ROOM},
        {"session_at": _in(days=1), "place": "javascript://alert(1)"},
        {"session_at": _in(days=1), "place": "x" * 501},
    ],
)
def test_a_missing_past_or_unsafe_time_and_place_is_refused(browser, session, step, body):
    found = step()
    assert browser(HR).change(f"/tasks/{found.id}/set_session", body).status_code == 422
    session.refresh(found)
    assert found.session_at is None


def test_a_step_that_is_not_a_session_or_is_done_has_no_time(browser, session, step):
    assert _set(browser, MANAGER, step("role_shadowing")) == 403
    done = step(status=TaskStatus.COMPLETED, completed_at=datetime.now(UTC))
    assert _set(browser, HR, done) == 403


@pytest.mark.parametrize(("days", "asked"), [(4, False), (3, True), (-2, True)])
def test_hr_is_asked_three_days_before(browser, step, days, asked):
    step("business_orientation", 20)
    step("workspace_setup", 20)
    found = step(days=days)
    needs = _hr_needs(browser, "session")
    assert [n["task_id"] for n in needs] == ([str(found.id)] if asked else [])
    if asked:
        assert _set(browser, HR, found) == 200
        assert _hr_needs(browser, "session") == []


@pytest.mark.parametrize("key", ["job_training", "meet_buddy_team"])
def test_the_manager_is_asked_for_their_own_sessions(browser, step, key):
    found = step(key)
    assert _team_needs(browser, found) == ["session"]
    assert _set(browser, MANAGER, found) == 200
    assert _team_needs(browser, found) == []


def test_a_joiner_is_not_blamed_when_no_time_was_set(browser, session, step):
    found = step(days=-2)
    assert waiting_on(found) == TaskParty.HR
    seen = _journey_task(browser, found)
    assert (seen["waiting_on"], seen["session"], seen["is_overdue"]) == ("hr", None, True)
    # Set for later than the due date: still late, still not the joiner's doing.
    assert _set(browser, HR, found) == 200
    session.refresh(found)
    assert waiting_on(found) == TaskParty.HR
    assert found.due_date < found.session_at.date()
    # Held, but the joiner has not finished the step.
    found.session_at = datetime.now(UTC) - timedelta(hours=1)
    assert waiting_on(found) == TaskParty.JOINER


def _did(browser, who, step, action, body=None):
    return browser(who).change(f"/tasks/{step.id}/{action}", body).status_code


def _held(session, step):
    step.session_at, step.session_place = datetime.now(UTC) - timedelta(hours=1), ROOM
    session.commit()


@pytest.mark.parametrize("status", [TaskStatus.NOT_STARTED, TaskStatus.IN_PROGRESS])
def test_a_joiner_cannot_finish_a_meeting_alone(browser, session, step, status):
    step(days=20)
    step("workspace_setup", 20)
    found = step("business_orientation", status=status)
    for held in (False, True):
        if held:
            _held(session, found)
        for who in (JOINER, MANAGER, "Divya Rao", "Rahul Verma"):
            assert _did(browser, who, found, "start") == 403
            assert _did(browser, who, found, "complete") == 403
        seen = _journey_task(browser, found)
        assert seen["confirmed_by"] == "hr"
        assert not {"start", "complete", "submit"} & set(seen["actions"])
        # Pressing Start earlier does not stop HR from being asked.
        assert len(_hr_needs(browser, "step" if held else "session")) == 1
    assert waiting_on(found) == TaskParty.HR
    assert "Mark it as done" in _hr_needs(browser, "step")[0]["detail"]

    assert _did(browser, HR, found, "complete") == 200
    session.refresh(found)
    assert found.status == TaskStatus.COMPLETED
    assert found.completed_by != found.assignment.employee_id
    assert _hr_needs(browser, "step") == []


def test_nobody_marks_a_meeting_as_done_before_its_time(browser, session, step):
    found = step("business_orientation")
    assert _set(browser, HR, found) == 200
    assert _did(browser, HR, found, "complete") == 403
    # The joiner did not come, so HR sets a new time.
    _held(session, found)
    assert _set(browser, HR, found) == 200
    lunch = step("meet_buddy_team", status=TaskStatus.IN_PROGRESS)
    assert _set(browser, MANAGER, lunch) == 200
    assert _did(browser, "Divya Rao", lunch, "complete") == 403
    _held(session, lunch)
    assert _did(browser, "Divya Rao", lunch, "complete") == 200


def test_training_is_sent_for_review_only_after_it_was_held(browser, session, step):
    found = step("job_training", status=TaskStatus.IN_PROGRESS)
    note = {"text": "I came to the training."}
    assert waiting_on(found) == TaskParty.MANAGER
    assert _did(browser, JOINER, found, "submit", note) == 403
    assert _set(browser, MANAGER, found) == 200
    assert _did(browser, JOINER, found, "submit", note) == 403
    _held(session, found)
    assert waiting_on(found) == TaskParty.JOINER
    assert _did(browser, JOINER, found, "submit", note) == 200
    assert _did(browser, MANAGER, found, "approve") == 200


def test_the_manager_is_asked_to_confirm_their_own_meeting(browser, session, step):
    found = step("job_training")
    found.definition.requires_review = False
    _held(session, found)
    assert _team_needs(browser, found) == ["held"]
    assert _did(browser, HR, found, "complete") == 403
    assert _did(browser, MANAGER, found, "complete") == 200
    assert _team_needs(browser, found) == []


def test_the_joiner_is_reminded_the_day_before_and_on_the_day(browser, session, step, settings):
    for key in ("business_orientation", "workspace_setup", "meet_buddy_team", "job_training"):
        step(key, 20)
    found = step()
    zone = ZoneInfo(settings.app_timezone)
    for days, shown in [(0, [True]), (1, [False]), (2, []), (-1, [])]:
        day = settings.today() + timedelta(days=days)
        found.session_at = datetime.combine(day, time(11), zone)
        found.session_place = "https://example.com/meet"
        session.commit()
        sessions = browser(JOINER).data("/me/journey")["sessions"]
        assert [s["is_today"] for s in sessions] == shown
    found.session_at = datetime.combine(settings.today(), time(11), zone)
    found.status, found.completed_at = TaskStatus.COMPLETED, datetime.now(UTC)
    session.commit()
    assert browser(JOINER).data("/me/journey")["sessions"] == []


def test_the_manager_reminds_hr_once_a_day(browser, session, step):
    found = step(days=-2)
    path = f"/tasks/{found.id}/remind"
    for who in (JOINER, HR, "Divya Rao", "Rahul Verma"):
        assert browser(who).change(path).status_code == 403
    assert browser(MANAGER).change(path).status_code == 200
    assert browser(MANAGER).change(path).status_code == 409

    need = _hr_needs(browser, "session")[0]
    assert "Ananya Sharma sent a reminder" in need["detail"]
    work = browser(HR).data("/hr/work?for_hr=true&limit=100")
    assert next(w for w in work if w["task_id"] == str(found.id))["reminded_at"]
    assert _journey_task(browser, found)["reminded_at"] is None
    log = session.scalars(select(AuditLog).where(AuditLog.entity_id == found.id)).all()
    assert [a.action for a in log].count("remind") == 1

    session.refresh(found)
    found.reminded_at -= timedelta(days=1)
    session.commit()
    assert browser(MANAGER).change(path).status_code == 200
    # Setting the time answers the reminder, and there is nothing left to chase.
    assert _set(browser, HR, found) == 200
    session.refresh(found)
    assert found.reminded_at is None
    assert browser(MANAGER).change(path).status_code == 403


def test_the_buddy_sees_the_reminder(browser, session, step):
    found = step("meet_buddy_team", -1)
    assert browser(MANAGER).change(f"/tasks/{found.id}/remind").status_code == 200
    joiners = browser("Divya Rao").data("/mentoring")["joiners"]
    tasks = [t for j in joiners for t in j["tasks"]]
    assert next(t for t in tasks if t["id"] == str(found.id))["reminded_at"]


def test_nothing_is_chased_before_it_is_late(browser, step):
    found = step("workspace_setup", 1)
    assert browser(MANAGER).change(f"/tasks/{found.id}/remind").status_code == 422
    own = step("job_training", -1)
    assert browser(MANAGER).change(f"/tasks/{own.id}/remind").status_code == 403


def test_a_request_to_it_or_hr_reaches_hr(browser, assignment):
    joiner = assignment(JOINER)
    path = f"/manager/joiners/{joiner.id}/support"
    words = "The laptop has not arrived."
    assert (
        browser(MANAGER)
        .change(
            path,
            {
                "type": "resource",
                "message": "Private words",
                "resource_url": "https://example.com/guide",
            },
        )
        .status_code
        == 200
    )
    sent = browser(MANAGER).change(path, {"type": "escalation", "message": words})
    assert sent.status_code == 200
    item = sent.json()["data"]["id"]

    assert [n["detail"] for n in _hr_needs(browser, "help")] == [words]
    support = browser(HR).data(f"/hr/joiners/{joiner.id}")["support"]
    assert {s["type"]: s["message"] for s in support if s["type"] != "one_on_one"} == {
        "resource": None,
        "escalation": words,
    }
    done = f"/hr/support/{item}/complete"
    assert browser(MANAGER).change(done).status_code == 403
    assert browser(HR).change(done).status_code == 200
    assert _hr_needs(browser, "help") == []
    assert browser(HR).change(done).status_code == 404
