"""One list of everything planned for the joiner, from HR, their manager and their buddy."""

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.models import BuddyCall, BuddySlot, SupportIntervention
from app.models.enums import CallStatus, InterventionStatus, InterventionType, TaskStatus

JOINER, MANAGER, HR = "Sneha Iyer", "Ananya Sharma", "Meera Nair"


@pytest.fixture
def me(assignment, session):
    """Sneha with nothing planned."""
    found = assignment(JOINER)
    for task in found.tasks:
        task.session_at = task.session_place = None
    session.query(SupportIntervention).update({"status": InterventionStatus.COMPLETED})
    session.query(BuddyCall).update({"status": CallStatus.DECLINED})
    session.commit()
    return found


@pytest.fixture
def at(settings):
    """A time on the company's clock, this many days from today."""
    zone = ZoneInfo(settings.app_timezone)
    return lambda days, hour=11: datetime.combine(
        settings.today() + timedelta(days=days), time(hour), zone
    )


def _meetings(browser):
    return browser(JOINER).data("/me/journey")["meetings"]


def _step(me, key="posh_pii_training"):
    step = next(t for t in me.tasks if t.definition.key == key)
    step.status, step.completed_at = TaskStatus.NOT_STARTED, None
    return step


def _call(session, me, status=CallStatus.PENDING, hours=30):
    start = datetime.now(UTC) + timedelta(hours=hours)
    slot = BuddySlot(buddy_id=me.buddy_id, starts_at=start, ends_at=start + timedelta(minutes=30))
    session.add(slot)
    session.flush()
    session.add(BuddyCall(assignment_id=me.id, slot_id=slot.id, status=status))
    session.commit()


def test_every_kind_is_listed_soonest_first_with_who_planned_it(browser, session, me, at):
    step = _step(me)
    session.commit()
    body = {"session_at": at(3).isoformat(), "place": "Meeting room 2"}
    assert browser(HR).change(f"/tasks/{step.id}/set_session", body).status_code == 200
    offer = {"type": "one_on_one", "message": "Your first weeks", "scheduled_at": at(2).isoformat()}
    path = f"/manager/joiners/{me.id}/support"
    assert browser(MANAGER).change(path, offer).status_code == 200
    _call(session, me)

    call, talk, training = _meetings(browser)
    assert (call["kind"], call["planned_by_role"]) == ("buddy_call", "joiner")
    assert call["waiting_for"] == me.buddy.full_name
    assert (talk["title"], talk["about"]) == (f"One-to-one with {MANAGER}", "Your first weeks")
    assert (talk["planned_by"], talk["planned_by_role"]) == (MANAGER, "manager")
    assert (training["planned_by"], training["planned_by_role"]) == (HR, "hr")
    assert (training["task_id"], training["place"]) == (str(step.id), "Meeting room 2")


def test_today_stays_and_what_is_over_goes(browser, session, me, at):
    step = _step(me)
    step.session_place = "Room"
    for days, shown in [(0, 1), (1, 1), (40, 1), (-1, 0)]:
        step.session_at = at(days, 0)
        session.commit()
        assert len(_meetings(browser)) == shown, days
    step.session_at, step.status = at(1), TaskStatus.COMPLETED
    step.completed_at = datetime.now(UTC)
    session.commit()
    assert _meetings(browser) == []


def test_only_calls_that_can_still_happen_are_listed(browser, session, me):
    _call(session, me, CallStatus.DECLINED)
    _call(session, me, CallStatus.CONFIRMED, hours=-5)
    assert _meetings(browser) == []
    _call(session, me, CallStatus.CONFIRMED, hours=6)
    (call,) = _meetings(browser)
    assert call["waiting_for"] is None


def test_a_finished_or_untimed_one_on_one_is_left_out(browser, session, me, at):
    for status, when in ((InterventionStatus.COMPLETED, at(2)), (InterventionStatus.OPEN, None)):
        session.add(
            SupportIntervention(
                assignment_id=me.id,
                created_by=me.manager_id,
                type=InterventionType.ONE_ON_ONE,
                status=status,
                message="Talk",
                scheduled_at=when,
                private_note="Only for me",
            )
        )
    session.commit()
    assert _meetings(browser) == []
    assert "Only for me" not in browser(JOINER).get("/api/me/journey").text


def test_a_time_with_nobody_on_record_names_the_team(browser, session, me, at):
    step = _step(me)
    step.session_at, step.session_place = at(1), "Room"
    session.commit()
    (found,) = _meetings(browser)
    assert (found["planned_by"], found["planned_by_role"]) == ("HR", "hr")


def test_nobody_sees_another_joiners_meetings(browser, session, me, at):
    step = _step(me)
    step.session_at, step.session_place = at(1), "Room"
    session.commit()
    others = browser("Kabir Malhotra").data("/me/journey")["meetings"]
    assert str(step.id) not in {m["task_id"] for m in others}
