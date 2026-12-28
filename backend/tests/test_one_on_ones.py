"""1:1s: the manager plans and keeps notes, and everyone else sees only the date and status."""

import json
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models import AuditLog, SupportIntervention
from app.services.progress import due_date_for

NOTE = "NOTE worried about the workload"


def _at(days):
    return (datetime.now(UTC) + timedelta(days=days)).replace(microsecond=0).isoformat()


@pytest.fixture
def base(assignment):
    return f"/manager/joiners/{assignment('Sneha Iyer').id}"


@pytest.fixture
def meeting(browser, base):
    """A 1:1 with Sneha planned for tomorrow. Returns its address."""
    body = {"type": "one_on_one", "message": "Let us talk.", "scheduled_at": _at(1)}
    saved = browser("Ananya Sharma").change(f"{base}/support", body)
    return f"/manager/support/{saved.json()['data']['id']}"


def test_notes_are_only_for_the_manager_who_wrote_them(browser, session, assignment, meeting, base):
    ananya = browser("Ananya Sharma")
    assert ananya.change(meeting, {"private_note": NOTE}).status_code == 200
    item = ananya.data(base)["interventions"][0]
    assert (item["private_note"], item["can_write_note"]) == (NOTE, True)

    joiner = assignment("Sneha Iyer")
    hr = browser("Meera Nair")
    seen = [
        browser("Sneha Iyer").data("/me/support"),
        hr.data(f"/hr/joiners/{joiner.id}"),
        hr.data("/hr/today"),
        browser("Divya Rao").data("/mentoring"),
    ]
    assert "NOTE" not in json.dumps(seen)
    logs = session.scalars(select(AuditLog)).all()
    assert "NOTE" not in str([(x.before, x.after, x.reason) for x in logs])
    assert "note" not in {h["action"] for h in hr.data(f"/hr/joiners/{joiner.id}")["history"]}
    support = hr.data(f"/hr/joiners/{joiner.id}")["support"][0]
    assert support.keys() == {"id", "type", "status", "scheduled_at", "created_at", "message"}
    assert support["message"] is None


def test_a_later_manager_starts_without_the_old_notes(
    browser, session, assignment, actor, meeting, base
):
    browser("Ananya Sharma").change(meeting, {"private_note": NOTE})
    assignment("Sneha Iyer").manager_id = actor("Rahul Verma").id
    session.commit()
    rahul = browser("Rahul Verma")
    item = rahul.data(base)["interventions"][0]
    assert (item["private_note"], item["can_write_note"]) == (None, False)
    assert rahul.change(meeting, {"private_note": "Mine"}).status_code == 403
    assert rahul.change(meeting, {"scheduled_at": _at(3)}).status_code == 200
    assert browser("Ananya Sharma").change(meeting, {"private_note": "x"}).status_code == 404


def test_moving_a_one_on_one_tells_the_joiner_again(browser, session, meeting):
    joiner, manager = browser("Sneha Iyer"), browser("Ananya Sharma")
    item = joiner.data("/me/support")["interventions"][0]
    joiner.change(f"/me/interventions/{item['id']}/acknowledge")
    moved = _at(4)
    assert manager.change(meeting, {"scheduled_at": moved}).status_code == 200
    now = joiner.data("/me/support")["interventions"][0]
    assert now["status"] == "open"
    assert datetime.fromisoformat(now["scheduled_at"]) == datetime.fromisoformat(moved)
    log = session.scalars(select(AuditLog).where(AuditLog.action == "move")).one()
    assert log.before["scheduled_at"] != log.after["scheduled_at"]


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({}, 422),
        ({"scheduled_at": None}, 422),
        ({"scheduled_at": "2020-01-01T10:00:00Z"}, 422),
        ({"private_note": "  "}, 422),
        ({"private_note": "x" * 2001}, 422),
        ({"status": "completed"}, 422),
        ({"private_note": None}, 200),
    ],
)
def test_changes_are_checked(browser, meeting, body, status):
    assert browser("Ananya Sharma").change(meeting, body).status_code == status


def test_a_finished_one_on_one_keeps_its_time_but_takes_notes(browser, meeting):
    manager = browser("Ananya Sharma")
    assert manager.change(f"{meeting}/complete").status_code == 200
    assert manager.change(meeting, {"scheduled_at": _at(2)}).status_code == 409
    assert manager.change(meeting, {"private_note": NOTE}).status_code == 200


def test_other_support_has_no_notes(browser, base):
    manager = browser("Ananya Sharma")
    body = {"type": "escalation", "message": "I am raising this with IT."}
    item = manager.change(f"{base}/support", body).json()["data"]["id"]
    assert manager.change(f"/manager/support/{item}", {"private_note": "x"}).status_code == 422


def test_only_their_own_manager_can_change_it(browser, meeting):
    for name, status in (("Rahul Verma", 404), ("Sneha Iyer", 403), ("Meera Nair", 403)):
        assert browser(name).change(meeting, {"private_note": "x"}).status_code == status


# The figures and the reminders


def test_the_figures_count_only_this_team(browser, meeting):
    manager = browser("Ananya Sharma")
    team, figures = manager.data("/manager/joiners"), manager.data("/manager/overview")
    assert figures["joiners"] == len(team) == 2
    assert figures["average_progress"] == round(sum(j["completion_percent"] for j in team) / 2)
    late = sum(j["overdue_joiner"] + j["overdue_others"] for j in team)
    assert figures["overdue"] == late > 0
    assert figures["upcoming_one_on_ones"] == 1
    assert figures["next_one_on_one"]["joiner_name"] == "Sneha Iyer"
    assert browser("Rahul Verma").data("/manager/overview")["upcoming_one_on_ones"] == 0


def test_figures_for_a_manager_without_joiners(browser):
    assert browser("Tara Bose").data("/manager/overview") == {
        "joiners": 0,
        "average_progress": None,
        "overdue": 0,
        "upcoming_one_on_ones": 0,
        "next_one_on_one": None,
    }
    assert browser("Sneha Iyer").get("/api/manager/overview").status_code == 403


def _reminders(browser, kind):
    actions = browser("Vikram Singh").data("/manager/actions")
    return [a for a in actions if a["kind"] == kind]


@pytest.mark.parametrize(
    ("day", "title"),
    [
        (11, None),
        (12, "Plan the Day 15 one-to-one"),
        (25, "Plan the Day 15 one-to-one"),
        (26, None),
        (27, "Plan the Day 30 one-to-one"),
        (41, None),
    ],
)
def test_one_on_ones_are_suggested_around_day_15_and_30(
    browser, session, assignment, settings, day, title
):
    joiner = assignment("Kabir Malhotra")
    joiner.joining_date = settings.today() - timedelta(days=day - 1)
    session.commit()
    assert [a["title"] for a in _reminders(browser, "plan_one_on_one")] == (
        [title] if title else []
    )


def test_a_planned_one_on_one_stops_the_reminder(browser, session, assignment):
    joiner = assignment("Kabir Malhotra")
    assert date.fromisoformat(
        _reminders(browser, "plan_one_on_one")[0]["due_date"]
    ) == due_date_for(joiner.joining_date, 15)
    body = {"type": "one_on_one", "message": "Let us talk.", "scheduled_at": _at(1)}
    browser("Vikram Singh").change(f"/manager/joiners/{joiner.id}/support", body)
    assert _reminders(browser, "plan_one_on_one") == []

    # When the time has passed, the manager is asked how it went, until they mark it as done.
    item = session.scalars(select(SupportIntervention)).one()
    item.scheduled_at = datetime.now(UTC) - timedelta(hours=2)
    session.commit()
    (ask,) = _reminders(browser, "finish_one_on_one")
    assert ask["support_id"] == str(item.id)
    browser("Vikram Singh").change(f"/manager/support/{item.id}/complete")
    assert _reminders(browser, "finish_one_on_one") == []
