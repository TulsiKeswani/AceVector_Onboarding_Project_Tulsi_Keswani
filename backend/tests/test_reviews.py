"""The 90-day review: written by the manager, read by HR, fair to the joiner."""

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.models import AuditLog
from app.models.enums import TaskParty, TaskStatus
from app.services.progress import due_date_for

NAME, MANAGER = "Rohan Gupta", "Ananya Sharma"
OPINION = {"rating": "good", "summary": "Learns fast and asks good questions."}


@pytest.fixture
def on_day(assignment, settings, session):
    """Moves someone to a day of their plan, with every step done on time."""
    zone = ZoneInfo(settings.app_timezone)

    def make(day, name=NAME):
        person = assignment(name)
        person.joining_date = settings.today() - timedelta(days=day - 1)
        for task in person.tasks:
            task.due_date = due_date_for(person.joining_date, task.definition.due_day)
            done = datetime.combine(task.due_date, time(12), zone).astimezone(UTC)
            task.status, task.completed_at, task.rework_count = TaskStatus.COMPLETED, done, 0
            task.submitted_at = task.link_requested_at = None
        session.commit()
        return person

    return make


def _row(browser, name=NAME, who=MANAGER):
    people = browser(who).data("/manager/reviews")["people"]
    return next(p for p in people if p["full_name"] == name)


def _write(browser, person, who=MANAGER, **changes):
    return browser(who).change(f"/manager/joiners/{person.id}/review", OPINION | changes)


def test_it_opens_on_day_90_and_not_before(browser, on_day):
    person = on_day(89)
    found = browser(MANAGER).data("/manager/reviews")
    assert NAME not in {p["full_name"] for p in found["people"]}
    assert found["next"]["full_name"] == NAME
    assert _write(browser, person).status_code == 422
    person = on_day(90)
    assert _row(browser)["rating"] is None
    assert _write(browser, person).status_code == 200


def test_the_manager_is_asked_until_it_is_written(browser, on_day):
    person = on_day(92)

    def asked():
        items = browser(MANAGER).data("/manager/actions?limit=100")
        return [i["joiner_name"] for i in items if i["kind"] == "write_review"]

    assert asked() == [NAME]
    _write(browser, person)
    assert asked() == []


def test_hr_reads_it_and_cannot_write_it(browser, on_day, session):
    person = on_day(90)
    hr = browser("Meera Nair")
    pending = hr.data("/hr/reviews")
    assert [(p["full_name"], p["rating"]) for p in pending] == [(NAME, None)]
    _write(browser, person)
    _write(browser, person, rating="very_good")  # The manager may correct it.
    [found] = hr.data(f"/hr/reviews?department={person.employee.department.name}")
    assert (found["rating"], found["summary"]) == ("very_good", OPINION["summary"])
    assert found["written_by"] == MANAGER
    assert hr.data("/hr/reviews?department=Nowhere") == []
    assert _write(browser, person, who="Meera Nair").status_code == 403
    logs = session.scalars(select(AuditLog).where(AuditLog.action == "review")).all()
    assert len(logs) == 2
    assert OPINION["summary"] not in str([(e.before, e.after, e.reason) for e in logs])


def test_nobody_else_sees_or_writes_it(browser, on_day):
    person = on_day(90)
    _write(browser, person)
    for who in (NAME, "Rahul Verma"):
        assert _write(browser, person, who=who).status_code == 403
    assert browser("Rahul Verma").data("/manager/reviews")["people"] == []
    assert OPINION["summary"] not in str(browser(NAME).data("/me/journey"))
    for path in ("/manager/reviews", "/hr/reviews"):
        assert browser(NAME).get(f"/api{path}").status_code == 403


@pytest.mark.parametrize("changes", [{"rating": "9"}, {"summary": " "}, {"summary": "x" * 501}])
def test_a_wrong_review_is_refused(browser, on_day, changes):
    assert _write(browser, on_day(90), **changes).status_code == 422


def _pick(person, fits):
    return next(
        t
        for t in person.tasks
        if t.definition.responsible == TaskParty.JOINER
        and t.definition.survey_checkpoint is None
        and fits(t)
    )


def test_only_their_own_lateness_counts_as_theirs(browser, on_day, session):
    person = on_day(90)
    first = _row(browser)
    assert (first["late_own"], first["late_others"], first["on_time"]) == (0, 0, first["steps"])

    def own(t):
        return not t.definition.needs_session and all(
            m["given_by"] == "company" for m in t.definition.materials
        )

    late = _pick(person, own)
    late.completed_at += timedelta(days=3)
    session.commit()
    assert (_row(browser)["late_own"], _row(browser)["late_others"]) == (1, 0)
    late.link_requested_at = late.completed_at  # They were waiting for a link.
    session.commit()
    assert (_row(browser)["late_own"], _row(browser)["late_others"]) == (0, 1)


def test_work_that_waits_to_be_checked_is_not_late(browser, on_day, session):
    person = on_day(95)
    task = _pick(person, lambda t: t.definition.requires_review)
    task.status, task.submitted_at, task.completed_at = (
        TaskStatus.SUBMITTED,
        task.completed_at,
        None,
    )
    session.commit()
    row = _row(browser)
    assert (row["done"], row["late_own"]) == (row["steps"], 0)


def test_a_missed_session_is_counted_and_needs_a_new_time(browser, on_day, session):
    person = on_day(90)
    task = _pick(person, lambda t: t.definition.needs_session)
    host = "Meera Nair" if task.definition.accountable == TaskParty.HR else MANAGER
    path = f"/tasks/{task.id}/missed_session"
    task.status, task.completed_at = TaskStatus.NOT_STARTED, None
    task.session_at, task.session_place = datetime.now(UTC) + timedelta(hours=2), "Room 2"
    session.commit()
    assert browser(host).change(path, {}).status_code == 403  # It has not taken place yet.
    task.session_at = datetime.now(UTC) - timedelta(hours=2)
    session.commit()
    assert browser(NAME).change(path, {}).status_code == 403
    assert browser(host).change(path, {}).status_code == 200
    session.expire_all()
    assert (task.session_at, task.missed_sessions) == (None, 1)
    assert _row(browser)["sessions_missed"] == 1


def test_a_missing_check_in_is_never_part_of_it(browser, on_day, session):
    """Some check-ins are confidential, so the manager must not notice one from the counts."""
    person = on_day(90)
    before = _row(browser)
    for task in person.tasks:
        if task.definition.survey_checkpoint is not None:
            task.status, task.completed_at = TaskStatus.NOT_STARTED, None
    session.commit()
    assert _row(browser) == before
