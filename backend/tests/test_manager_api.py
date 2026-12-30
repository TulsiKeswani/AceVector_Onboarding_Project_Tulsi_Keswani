import json
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import event, select

from app.models import AuditLog, HrManagerNote, RiskAlert, SupportIntervention
from app.models.enums import AlertStatus, CallStatus, TaskStatus

READS = ["overview", "joiners", "actions", "alerts", "notes"]


def _card(manager, name):
    return next(j for j in manager.data("/manager/joiners") if j["full_name"] == name)


def _detail(manager, name):
    return manager.data(f"/manager/joiners/{_card(manager, name)['assignment_id']}")


def _task(detail, title):
    return next(t for t in detail["tasks"] if t["title"].startswith(title))


def _support(**changes):
    return {"type": "one_on_one", "message": "Let's talk through your open tasks."} | changes


# Who may see what


@pytest.mark.parametrize("path", READS)
def test_only_managers_can_use_these_pages(browser, path):
    assert browser().get(f"/api/manager/{path}").status_code == 401
    for name in ("Sneha Iyer", "Divya Rao", "Meera Nair"):
        assert browser(name).get(f"/api/manager/{path}").status_code == 403


def test_a_manager_sees_only_their_own_joiners(browser):
    def names(manager):
        return {j["full_name"] for j in browser(manager).data("/manager/joiners")}

    assert names("Ananya Sharma") == {"Rohan Gupta", "Sneha Iyer"}
    assert names("Rahul Verma") == {"Aarav Mehta"}
    assert names("Tara Bose") == set()
    for path in READS:
        text = json.dumps(browser("Rahul Verma").data(f"/manager/{path}"))
        assert "Sneha" not in text and "Priya" not in text


def test_another_managers_joiner_cannot_be_read_or_changed(browser, session):
    owner, other = browser("Ananya Sharma"), browser("Rahul Verma")
    detail = _detail(owner, "Sneha Iyer")
    base = f"/manager/joiners/{detail['assignment_id']}"
    alert = detail["alert"]["id"]
    owner.change(f"{base}/support", _support())
    item = session.scalars(select(SupportIntervention)).one()
    before = len(session.scalars(select(AuditLog)).all())

    assert other.get(f"/api{base}").status_code == 403
    assert other.get(f"/api{base}/buddy-options").status_code == 403
    buddy = {"buddy_id": detail["assignment_id"]}
    feedback = {"body": "Hi", "shared_with_joiner": True}
    task = _task(detail, "Performance")["id"]
    for path, body, status in [
        (f"{base}/support", _support(), 403),
        (f"{base}/buddy", buddy, 403),
        (f"{base}/feedback", feedback, 403),
        (f"/manager/support/{item.id}/complete", None, 404),
        (f"/manager/alerts/{alert}/resolve", {"note": "Done"}, 404),
        (f"/tasks/{task}/start", None, 403),
    ]:
        assert other.change(path, body).status_code == status, path
    assert len(session.scalars(select(AuditLog)).all()) == before


def test_buddy_messages_are_never_shown_to_the_manager(browser):
    detail = _detail(browser("Neha Kapoor"), "Priya Nair")
    assert "feature release would be a good first one" not in json.dumps(detail)
    assert not {"questions", "calls"} & detail.keys()


def test_joiner_history_shows_task_events_only(browser):
    manager = browser("Ananya Sharma")
    base = f"/manager/joiners/{_card(manager, 'Sneha Iyer')['assignment_id']}"
    manager.change(f"{base}/support", _support())
    task = _task(_detail(manager, "Sneha Iyer"), "Performance")
    manager.change(f"/tasks/{task['id']}/start")
    history = _detail(manager, "Sneha Iyer")["history"]
    assert [(h["who"], h["action"], h["status_after"]) for h in history] == [
        ("Ananya Sharma", "start", "in_progress")
    ]


# What needs attention


def test_joiners_who_need_help_come_first(browser):
    first, second = browser("Ananya Sharma").data("/manager/joiners")
    assert (first["full_name"], first["alert_status"]) == ("Sneha Iyer", "open")
    assert first["band"] in {"at_risk", "delayed"}
    codes = {s["code"] for s in first["signals"]}
    assert {"compliance_overdue", "others_overdue"} <= codes
    posh = next(s for s in first["signals"] if s["code"] == "compliance_overdue")
    assert posh["tasks"] == ["POSH & PII Training"]
    assert (second["full_name"], second["band"]) == ("Rohan Gupta", "on_track")


def test_actions_list_only_what_waits_on_the_manager(browser):
    def kinds(name):
        return {(a["kind"], a["title"]) for a in browser(name).data("/manager/actions")}

    assert any(kind == "review" for kind, _ in kinds("Rahul Verma"))
    assert any(kind == "link" for kind, _ in kinds("Neha Kapoor"))
    assert all("POSH" not in title for _, title in kinds("Ananya Sharma"))


def test_pages_have_limits(browser):
    manager = browser("Ananya Sharma")
    page = manager.get("/api/manager/joiners?limit=1&offset=1").json()
    assert [j["full_name"] for j in page["data"]] == ["Rohan Gupta"]
    assert page["meta"]["pagination"] == {"limit": 1, "offset": 1, "total": 2}
    for query in ("limit=0", "limit=101", "offset=-1"):
        assert manager.get(f"/api/manager/joiners?{query}").status_code == 422


def test_team_list_uses_a_fixed_number_of_queries(browser, engine):
    def count(name):
        person, seen = browser(name), []
        person.data("/manager/joiners")  # The first look may update alerts.

        def record(*args):
            if args[2].lstrip().upper().startswith("SELECT"):
                seen.append(args[2])

        event.listen(engine, "before_cursor_execute", record)
        person.data("/manager/joiners")
        event.remove(engine, "before_cursor_execute", record)
        return len(seen)

    assert count("Rahul Verma") == count("Ananya Sharma") < 25


def test_alert_appears_when_time_passes(browser, session, assignment, settings):
    """Nobody changed anything; the due dates simply went by."""
    joiner = assignment("Kabir Malhotra")
    manager = browser("Vikram Singh")
    assert manager.data("/manager/alerts") == []
    for task in joiner.tasks:
        if task.status != TaskStatus.COMPLETED:
            task.due_date = settings.today() - timedelta(days=1)
    session.flush()
    for _ in range(2):
        alerts = manager.data("/manager/alerts")
        assert [(a["joiner_name"], a["status"]) for a in alerts] == [("Kabir Malhotra", "open")]


# Acting on it


def test_alert_goes_from_support_to_resolved(browser, session):
    manager, joiner = browser("Ananya Sharma"), browser("Sneha Iyer")
    alert = manager.data("/manager/alerts")[0]
    base = f"/manager/joiners/{alert['assignment_id']}"
    when = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    assert manager.change(f"{base}/support", _support(scheduled_at=when)).status_code == 200
    assert manager.data("/manager/alerts")[0]["status"] == "support_sent"

    seen = joiner.data("/me/support")["interventions"][0]
    assert (seen["message"], seen["status"]) == (_support()["message"], "open")
    joiner.change(f"/me/interventions/{seen['id']}/acknowledge")
    assert _detail(manager, "Sneha Iyer")["interventions"][0]["status"] == "acknowledged"
    done = f"/manager/support/{seen['id']}/complete"
    assert manager.change(done).status_code == 200
    assert manager.change(done).status_code == 409

    path = f"/manager/alerts/{alert['id']}/resolve"
    assert manager.change(path, {"note": "  "}).status_code == 422
    assert manager.change(path, {"note": "SECRET access fixed"}).status_code == 200
    assert manager.change(path, {"note": "Again"}).status_code == 409
    # It stays resolved, because nothing new has gone wrong.
    after = manager.data("/manager/alerts")
    assert [(a["status"], a["resolution_note"]) for a in after] == [
        ("resolved", "SECRET access fixed")
    ]
    logs = session.scalars(select(AuditLog)).all()
    assert "SECRET" not in str([(x.before, x.after, x.reason) for x in logs])
    actions = {x.action for x in logs if x.entity_type == "risk_alert"}
    assert {"support_sent", "resolved"} <= actions


def test_double_click_sends_support_once(browser, session):
    manager = browser("Ananya Sharma")
    path = f"/manager/joiners/{_card(manager, 'Sneha Iyer')['assignment_id']}/support"
    for _ in range(2):
        assert manager.change(path, _support(), key="same-click-1").status_code == 200
    assert len(session.scalars(select(SupportIntervention)).all()) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"message": " "},
        {"message": "x" * 2001},
        {"type": "fire"},
        {"type": "resource"},
        {"type": "resource", "resource_url": "javascript:alert(1)"},
        {"scheduled_at": "2020-01-01T10:00:00Z"},
        {"scheduled_at": "2030-01-01T10:00:00"},
        {"status": "completed"},
    ],
)
def test_invalid_support_is_refused(browser, session, change):
    manager = browser("Ananya Sharma")
    path = f"/manager/joiners/{_card(manager, 'Sneha Iyer')['assignment_id']}/support"
    assert manager.change(path, _support(**change)).status_code == 422
    assert session.scalars(select(SupportIntervention)).all() == []
    assert session.scalars(select(RiskAlert)).one().status == AlertStatus.OPEN


def test_reviewing_submitted_work(browser):
    manager, joiner = browser("Rahul Verma"), browser("Aarav Mehta")
    review = next(a for a in manager.data("/manager/actions") if a["kind"] == "review")
    path = f"/tasks/{review['task_id']}"
    assert manager.change(f"{path}/request_changes", {"text": ""}).status_code == 422
    text = {"text": "Please add a test."}
    assert manager.change(f"{path}/request_changes", text).status_code == 200
    task = next(t for t in joiner.data("/me/journey")["tasks"] if t["id"] == review["task_id"])
    assert (task["status"], task["feedback"][0]["body"]) == ("in_progress", text["text"])
    assert joiner.change(f"{path}/submit", {"text": "Added the test."}).status_code == 200
    assert manager.change(f"{path}/approve").status_code == 200
    assert _task(_detail(manager, "Aarav Mehta"), review["title"])["status"] == "completed"


def test_adding_the_link_a_joiner_asked_for(browser):
    manager = browser("Neha Kapoor")
    item = next(a for a in manager.data("/manager/actions") if a["kind"] == "link")
    path = f"/tasks/{item['task_id']}/attach_link"
    assert manager.change(path, {"link": "javascript:alert(1)"}).status_code == 422
    assert manager.change(path, {"link": "https://example.com/pull/1"}).status_code == 200
    assert all(a["kind"] != "link" for a in manager.data("/manager/actions"))
    task = _task(browser("Priya Nair").data("/me/journey"), item["title"])
    assert [i["url"] for i in task["shared"]] == ["https://example.com/pull/1"]


def test_exceptions_need_a_reason_and_never_touch_compliance(browser):
    manager = browser("Ananya Sharma")
    detail = _detail(manager, "Sneha Iyer")
    posh, training = _task(detail, "POSH"), _task(detail, "People Operations Training")
    assert posh["actions"] == []
    assert {"extend", "override"} <= set(training["actions"])
    for action in ("approve", "override", "extend"):
        body = {"text": "Please", "status": "completed", "due_date": "2030-01-01"}
        assert manager.change(f"/tasks/{posh['id']}/{action}", body).status_code == 403

    path = f"/tasks/{training['id']}"
    later = (date.fromisoformat(training["due_date"]) + timedelta(days=5)).isoformat()
    assert manager.change(f"{path}/extend", {"due_date": later}).status_code == 422
    body = {"due_date": later, "text": "Waiting for system access"}
    assert manager.change(f"{path}/extend", body).status_code == 200
    after = _detail(manager, "Sneha Iyer")
    assert _task(after, "People Operations Training")["due_date"] == later
    assert after["history"][0]["reason"] == "Waiting for system access"
    # Nothing else on the calendar moved.
    dates = [{t["id"]: t["due_date"] for t in d["tasks"]} for d in (detail, after)]
    assert {k for k in dates[0] if dates[0][k] != dates[1][k]} == {training["id"]}


def test_private_feedback_stays_private(browser):
    manager, joiner = browser("Ananya Sharma"), browser("Sneha Iyer")
    detail = _detail(manager, "Sneha Iyer")
    path = f"/manager/joiners/{detail['assignment_id']}/feedback"
    for body, shared in (("PRIVATE-NOTE", False), ("Great start", True)):
        change = {"body": body, "shared_with_joiner": shared, "rating": 4}
        assert manager.change(path, change).status_code == 200
    assert len(_detail(manager, "Sneha Iyer")["feedback"]) == 2
    text = json.dumps([joiner.data("/me/support"), joiner.data("/me/journey")])
    assert "Great start" in text and "PRIVATE-NOTE" not in text

    wrong_task = _task(_detail(manager, "Rohan Gupta"), "POSH")["id"]
    bad = {"body": "Hi", "shared_with_joiner": True, "task_id": wrong_task}
    assert manager.change(path, bad).status_code == 422
    assert manager.change(path, {"body": "Hi"}).status_code == 422


def test_changing_the_buddy(browser, assignment, actor):
    manager, joiner = browser("Neha Kapoor"), browser("Priya Nair")
    slot = joiner.data("/me/buddy")["open_slots"][0]["id"]
    joiner.change("/me/buddy/calls", {"slot_id": slot})
    path = f"/manager/joiners/{assignment('Priya Nair').id}"

    options = manager.data(f"{path}/buddy-options")
    names = [o["full_name"] for o in options]
    assert set(names[:2]) == {"Isha Menon", "Karan Joshi"}
    assert not {"Aarav Mehta", "Priya Nair", "Neha Kapoor", "Meera Nair"} & set(names)

    for person in ("Aarav Mehta", "Priya Nair", "Neha Kapoor", "Meera Nair"):
        body = {"buddy_id": str(actor(person).id)}
        assert manager.change(f"{path}/buddy", body).status_code == 422, person
    karan = next(o["id"] for o in options if o["full_name"] == "Karan Joshi")
    assert manager.change(f"{path}/buddy", {"buddy_id": karan}).status_code == 200
    assert manager.change(f"{path}/buddy", {"buddy_id": karan}).status_code == 409
    assert joiner.data("/me/support")["buddy"]["full_name"] == "Karan Joshi"
    assert joiner.data("/me/buddy")["calls"][0]["status"] == CallStatus.RESCHEDULED


def test_a_missing_buddy_is_flagged(browser, session, assignment):
    assignment("Sneha Iyer").buddy_id = None
    session.flush()
    manager = browser("Ananya Sharma")
    assert _card(manager, "Sneha Iyer")["buddy_name"] is None
    actions = manager.data("/manager/actions")
    missing = [a for a in actions if a["kind"] == "assign_buddy"]
    assert [a["joiner_name"] for a in missing] == ["Sneha Iyer"]
    # Joiners who wait for a link or a review come first, then work that is already late.
    order = [(a["kind"] not in ("link", "review"), not a["is_overdue"]) for a in actions]
    assert order == sorted(order)
    path = f"/manager/joiners/{assignment('Sneha Iyer').id}/support"
    assert manager.change(path, _support(type="buddy_pairing")).status_code == 422


def test_hr_notes_reach_only_their_manager(browser, session, assignment, actor):
    note = HrManagerNote(
        author_id=actor("Meera Nair").id,
        manager_id=actor("Ananya Sharma").id,
        assignment_id=assignment("Sneha Iyer").id,
        body="IT has fixed system access.",
    )
    session.add(note)
    session.flush()
    path = f"/manager/notes/{note.id}/read"
    other, manager = browser("Rahul Verma"), browser("Ananya Sharma")
    assert other.data("/manager/notes") == []
    assert other.change(path).status_code == 404
    seen = manager.data("/manager/notes")[0]
    assert (seen["joiner_name"], seen["author_name"], seen["read"]) == (
        "Sneha Iyer",
        "Meera Nair",
        False,
    )
    assert manager.change(path).status_code == 200
    assert manager.data("/manager/notes")[0]["read"] is True
    assert browser("Sneha Iyer").data("/me/support")["hr_notes"] == []


def test_waiting_work_comes_in_pages(browser):
    manager = browser("Ananya Sharma")
    everything = manager.data("/manager/actions?limit=100")
    page = manager.get("/api/manager/actions?limit=1&offset=1").json()
    assert page["data"] == everything[1:2]
    assert page["meta"]["pagination"] == {"limit": 1, "offset": 1, "total": len(everything)}
    assert manager.get("/api/manager/actions?limit=101").status_code == 422


def test_each_joiner_comes_with_what_the_manager_can_do(browser, assignment):
    def texts(manager, name):
        cards = manager.data("/manager/joiners")
        return [s["text"] for s in next(c for c in cards if c["full_name"] == name)["next_steps"]]

    # A review comes first, because the joiner cannot go on without it.
    assert texts(browser("Rahul Verma"), "Aarav Mehta") == [
        "Review Shadow a Code Review",
        "Finish Go-Live, Certification & Welcome Kit",
    ]
    ananya = browser("Ananya Sharma")
    assert texts(ananya, "Rohan Gupta") == []
    orientation, talk, workspace, lunch, _ = texts(ananya, "Sneha Iyer")
    assert orientation == "Remind HR about Business Orientation"
    # Mandatory training is named first.
    assert talk == "Talk with them about POSH & PII Training and People Operations Training"
    assert workspace == "Remind HR that Workspace & Systems Setup is waiting on IT support"
    assert lunch == "Remind their buddy about Meet Your Buddy & Team Lunch"

    # A reminder is not suggested again on the same day.
    card = next(c for c in ananya.data("/manager/joiners") if c["full_name"] == "Sneha Iyer")
    assert ananya.change(f"/tasks/{card['next_steps'][0]['task_id']}/remind", {}).status_code == 200
    assert orientation not in texts(ananya, "Sneha Iyer")

    # Without a buddy there is nobody to remind.
    assignment("Sneha Iyer").buddy_id = None
    left = texts(ananya, "Sneha Iyer")
    assert "Choose a buddy" in left and lunch not in left


def test_late_steps_on_the_manager_are_counted_as_theirs(browser):
    (aarav,) = browser("Rahul Verma").data("/manager/joiners")
    assert (aarav["overdue_joiner"], aarav["overdue_others"], aarav["overdue_you"]) == (0, 2, 2)
