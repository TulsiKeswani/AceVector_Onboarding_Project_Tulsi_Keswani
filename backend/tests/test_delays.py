"""Why steps are late, and who they wait on."""

from datetime import UTC, datetime, timedelta

import pytest

from app.models.enums import DelayCause, InviteStatus, TaskParty, TaskStatus
from app.services.delays import cause_of

NOW = datetime.now(UTC)
PAST, AHEAD = NOW - timedelta(days=1), NOW + timedelta(days=2)


@pytest.fixture
def hr(browser):
    return browser("Meera Nair")


def _late(task, settings, key, **changes):
    step = task("Sneha Iyer", key)
    values = {
        "status": TaskStatus.NOT_STARTED,
        "completed_at": None,
        "session_at": None,
        "session_place": None,
        "link_requested_at": None,
        "rework_count": 0,
        "due_date": settings.today() - timedelta(days=3),
    }
    if "session_at" in changes:
        values["session_place"] = "Room 1"
    for name, value in (values | changes).items():
        setattr(step, name, value)
    return step


@pytest.mark.parametrize(
    ("key", "changes", "expected"),
    [
        ("workspace_setup", {}, DelayCause.NO_TIME),
        ("workspace_setup", {"session_at": AHEAD}, DelayCause.SESSION_AHEAD),
        ("workspace_setup", {"session_at": PAST}, DelayCause.NOT_CONFIRMED),
        ("workspace_setup", {"status": TaskStatus.IN_PROGRESS}, DelayCause.STARTED),
        ("business_orientation", {"status": TaskStatus.IN_PROGRESS}, DelayCause.NO_TIME),
        ("business_orientation", {"session_at": PAST}, DelayCause.NOT_CONFIRMED),
        ("job_training", {"status": TaskStatus.SUBMITTED}, DelayCause.NOT_CHECKED),
        ("job_training", {"session_at": PAST}, DelayCause.NOT_STARTED),
        (
            "job_training",
            {"session_at": PAST, "status": TaskStatus.IN_PROGRESS, "rework_count": 1},
            DelayCause.SENT_BACK,
        ),
    ],
)
def test_the_reason_comes_from_the_record(task, settings, key, changes, expected):
    step = _late(task, settings, key, **changes)
    assert cause_of(step, settings.today()) == expected


def test_a_missing_buddy_or_sign_in_is_the_reason(task, settings, assignment):
    today, plan = settings.today(), assignment("Sneha Iyer")
    plan.buddy_id = None
    assert cause_of(_late(task, settings, "meet_buddy_team"), today) == DelayCause.NO_BUDDY
    plan.employee.password_hash = None
    plan.employee.invite_status = InviteStatus.FAILED
    own = next(
        t
        for t in plan.tasks
        if t.definition.responsible == TaskParty.JOINER and not t.definition.needs_session
    )
    step = _late(task, settings, own.definition.key)
    assert cause_of(step, today) == DelayCause.CANNOT_SIGN_IN


def test_a_step_on_time_or_done_has_no_reason(task, settings):
    today = settings.today()
    assert cause_of(_late(task, settings, "workspace_setup", due_date=today), today) is None
    done = {"status": TaskStatus.COMPLETED, "completed_at": NOW}
    assert cause_of(_late(task, settings, "workspace_setup", **done), today) is None


def test_every_late_step_has_one_reason_and_one_person(hr):
    departments = hr.data("/hr/overview")["departments"]
    assert sum(d["overdue"] for d in departments) > 0
    for d in departments:
        assert sum(r["steps"] for r in d["reasons"]) == d["overdue"]
        assert sum(h["steps"] for h in d["held_by"]) == d["overdue"]
        assert d["daily_progress"][-1]["percent"] == d["completion_percent"]
        assert d["daily_progress"][-1]["planned"] == d["expected_percent"]
    each = [d["overdue"] / d["joiners"] for d in departments]
    assert each == sorted(each, reverse=True)


def test_each_number_opens_exactly_those_steps(hr):
    for d in hr.data("/hr/overview")["departments"]:
        for reason in d["reasons"]:
            path = f"/hr/work?due=overdue&department={d['name']}&cause={reason['cause']}&limit=100"
            items = hr.data(path)
            assert len(items) == reason["steps"]
            assert {i["cause"] for i in items} == {reason["cause"]}
    assert all(i["cause"] is None for i in hr.data("/hr/work?due=soon&limit=100"))


def test_only_hr_sees_departments(browser):
    for name in ("Ananya Sharma", "Sneha Iyer"):
        assert browser(name).get("/api/hr/overview").status_code == 403


def test_hr_can_ask_why_a_department_is_behind(ai):
    hr, _ = ai("Meera Nair", None)
    question = {"question": "Which department is falling behind, and why?"}
    answer = hr.post("/api/hr/ask", json=question).json()["data"]["answer"]
    assert "Reasons for the overdue steps: " in answer
