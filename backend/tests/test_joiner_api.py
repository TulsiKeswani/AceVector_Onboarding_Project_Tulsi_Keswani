import json
import uuid

import pytest
from sqlalchemy import event, select

from app.models import (
    AuditLog,
    Feedback,
    HrManagerNote,
    PulseSurvey,
    RiskAlert,
    SupportIntervention,
)
from app.models.enums import InterventionType, TaskStatus

READS = ["/me/journey", "/me/support", "/me/resources", "/me/surveys", "/me/buddy", "/mentoring"]


def _task(journey, title):
    return next(t for t in journey["tasks"] if t["title"].startswith(title))


@pytest.mark.parametrize("path", READS)
def test_everything_needs_sign_in(browser, path):
    assert browser().get(f"/api{path}").status_code == 401


def test_changes_need_sign_in(browser):
    for path in ("/me/surveys", "/me/buddy/questions", f"/tasks/{uuid.uuid4()}/start"):
        assert browser().change(path, {}).status_code == 401


def test_people_without_a_plan_get_a_clear_answer(browser):
    for name in ("Rahul Verma", "Meera Nair", "Karan Joshi"):
        response = browser(name).get("/api/me/journey")
        assert response.status_code == 404
        assert response.json()["error"]["message"] == "You do not have an onboarding plan."


@pytest.mark.parametrize(
    ("name", "percent", "pace", "focus"),
    [
        ("Aarav Mehta", 77, "waiting", "You have done your part"),
        ("Priya Nair", 45, "waiting", "Product Engineering Training"),
        ("Rohan Gupta", 91, "on_pace", "You are all caught up"),
        ("Sneha Iyer", 36, "catch_up", "POSH & PII Training"),
        ("Kabir Malhotra", 59, "on_pace", "Functional Business Overview"),
    ],
)
def test_journey_for_each_joiner(browser, name, percent, pace, focus):
    journey = browser(name).data("/me/journey")
    assert journey["full_name"] == name
    assert (journey["completion_percent"], journey["pace"]) == (percent, pace)
    assert journey["focus"]["title"] == focus
    assert len(journey["tasks"]) == 22
    assert round(100 * sum(p["completed"] for p in journey["phases"]) / 22) == percent


def test_each_step_says_who_does_it_and_who_manages_it(browser):
    tasks = {t["title"]: t for t in browser("Sneha Iyer").data("/me/journey")["tasks"]}
    found = {
        name: (tasks[name]["responsible"], tasks[name]["accountable"])
        for name in ("Workspace & Systems Setup", "Meet Your Buddy & Team Lunch", "Manager Brief")
    }
    assert found == {
        "Workspace & Systems Setup": ("it", "hr"),
        "Meet Your Buddy & Team Lunch": ("buddy", "manager"),
        "Manager Brief": ("manager", "manager"),
    }


def test_journey_never_shows_risk_or_exception_tools(browser):
    text = json.dumps(browser("Sneha Iyer").data("/me/journey"))
    for hidden in ("score", "risk", "band", "override", "extend"):
        assert hidden not in text


def test_journey_uses_a_fixed_number_of_queries(browser, engine):
    client, queries = browser("Aarav Mehta"), []

    def count(*args):
        if args[2].lstrip().upper().startswith("SELECT"):
            queries.append(args[2])

    event.listen(engine, "before_cursor_execute", count)
    client.data("/me/journey")
    event.remove(engine, "before_cursor_execute", count)
    # One of them reads each step's description once, however many people share it.
    assert len(queries) <= 12


def test_completing_a_task_updates_progress(browser):
    client = browser("Sneha Iyer")
    task = _task(client.data("/me/journey"), "Functional Business Overview")
    assert task["actions"] == ["request_link", "start"]
    assert client.change(f"/tasks/{task['id']}/start").status_code == 200
    assert client.change(f"/tasks/{task['id']}/complete").json()["data"]["status"] == "completed"
    assert client.data("/me/journey")["completion_percent"] == 41


def test_joiner_cannot_finish_reviewed_or_other_peoples_tasks(browser):
    client = browser("Sneha Iyer")
    journey = client.data("/me/journey")
    posh = _task(journey, "POSH")["id"]
    assert client.change(f"/tasks/{posh}/start").status_code == 200
    for action in ("complete", "approve", "override", "extend"):
        body = {"text": "please", "status": "completed", "due_date": "2099-01-01"}
        assert client.change(f"/tasks/{posh}/{action}", body).status_code == 403
    workspace = _task(journey, "Workspace")["id"]
    assert client.change(f"/tasks/{workspace}/start").status_code == 403


def test_cannot_touch_another_joiners_task(browser):
    task = _task(browser("Sneha Iyer").data("/me/journey"), "Functional Business Overview")["id"]
    other = browser("Priya Nair")
    real = other.change(f"/tasks/{task}/start")
    missing = other.change(f"/tasks/{uuid.uuid4()}/start")
    assert real.status_code == missing.status_code == 403
    assert real.json()["error"] == missing.json()["error"]


def test_double_click_changes_things_once(browser, session):
    client = browser("Sneha Iyer")
    task = _task(client.data("/me/journey"), "Functional Business Overview")["id"]
    first = client.change(f"/tasks/{task}/start", key="same-key-123")
    second = client.change(f"/tasks/{task}/start", key="same-key-123")
    assert first.json()["data"] == second.json()["data"]
    logs = session.scalars(select(AuditLog).where(AuditLog.entity_id == uuid.UUID(task))).all()
    assert len(logs) == 1
    # The same key cannot be used for something else.
    assert client.change(f"/tasks/{task}/complete", key="same-key-123").status_code == 409


def test_change_without_a_key_is_refused(browser):
    task = _task(browser("Sneha Iyer").data("/me/journey"), "Functional Business Overview")["id"]
    assert browser("Sneha Iyer").post(f"/api/tasks/{task}/start").status_code == 422


def test_failed_change_saves_nothing(browser, session):
    client = browser("Sneha Iyer")
    before = len(session.scalars(select(AuditLog)).all())
    task = _task(client.data("/me/journey"), "Workspace")["id"]
    client.change(f"/tasks/{task}/start")
    assert len(session.scalars(select(AuditLog)).all()) == before


def test_only_shared_feedback_and_notes_are_visible(browser, session, assignment, actor):
    a, manager, hr = assignment("Rohan Gupta"), actor("Ananya Sharma"), actor("Meera Nair")
    session.add(Feedback(assignment_id=a.id, author_id=manager.id, body="PRIVATE-FEEDBACK"))
    for body, shared in (("PRIVATE-NOTE", False), ("Shared note", True)):
        session.add(
            HrManagerNote(
                author_id=hr.id,
                manager_id=manager.id,
                assignment_id=a.id,
                body=body,
                shared_with_joiner=shared,
            )
        )
    session.commit()
    client = browser("Rohan Gupta")
    support = client.data("/me/support")
    assert "PRIVATE" not in json.dumps(support) + json.dumps(client.data("/me/journey"))
    assert [n["body"] for n in support["hr_notes"]] == ["Shared note"]
    assert len(support["feedback"]) == 1

    note = support["hr_notes"][0]["id"]
    assert client.change(f"/me/hr-notes/{note}/acknowledge").status_code == 200
    assert client.data("/me/support")["hr_notes"][0]["acknowledged"] is True
    hidden = session.scalars(select(HrManagerNote).where(~HrManagerNote.shared_with_joiner)).one()
    assert client.change(f"/me/hr-notes/{hidden.id}/acknowledge").status_code == 404


def test_acknowledging_support(browser, session, assignment):
    a = assignment("Sneha Iyer")
    item = SupportIntervention(
        assignment_id=a.id,
        created_by=a.manager_id,
        type=InterventionType.ONE_ON_ONE,
        message="Let us talk tomorrow.",
    )
    session.add(item)
    session.commit()
    path = f"/me/interventions/{item.id}/acknowledge"
    assert browser("Priya Nair").change(path).status_code == 404
    assert browser("Sneha Iyer").change(path).json()["data"]["status"] == "acknowledged"


def test_resources_are_limited_to_the_role(browser):
    titles = {r["title"] for r in browser("Sneha Iyer").data("/me/resources")}
    assert "People Operations Starter Guide" in titles
    assert "POSH & PII Guide" in titles
    assert "Software Engineering Starter Guide" not in titles


def test_survey_states(browser):
    states = {s["checkpoint_day"]: s["state"] for s in browser("Sneha Iyer").data("/me/surveys")}
    assert states == {
        7: "submitted",
        14: "upcoming",
        30: "upcoming",
        60: "upcoming",
        90: "upcoming",
    }


def test_survey_completes_its_task_and_raises_risk(browser, session, assignment):
    """Negative Day 30 feedback, one of the live-change scenarios."""
    a = assignment("Aarav Mehta")
    session.delete(a.surveys[-1])
    survey_task = next(t for t in a.tasks if t.definition.survey_checkpoint == 30)
    survey_task.status, survey_task.completed_at = TaskStatus.NOT_STARTED, None
    session.commit()

    client = browser("Aarav Mehta")
    journey = client.data("/me/journey")
    assert journey["focus"]["title"] == "30-Day Experience Survey"
    body = {
        "checkpoint_day": 30,
        "rating": 1,
        "blocker_tag": "missing_support",
        "comment": "PRIVATE-COMMENT",
        "visibility": "share_with_hr",
    }
    assert client.change("/me/surveys", body).status_code == 200
    assert client.data("/me/journey")["completion_percent"] == 77
    alert = session.scalars(select(RiskAlert).where(RiskAlert.assignment_id == a.id)).one()
    assert "pulse_low" in {s["code"] for s in alert.signals}
    logs = session.scalars(select(AuditLog)).all()
    assert "PRIVATE-COMMENT" not in str([(x.before, x.after, x.reason) for x in logs])
    assert client.change("/me/surveys", body).status_code == 409


@pytest.mark.parametrize(
    "change", [{"checkpoint_day": 14}, {"rating": 0}, {"rating": 6}, {"rating": 4.5}, {"x": 1}]
)
def test_invalid_surveys_are_refused(browser, session, change):
    before = len(session.scalars(select(PulseSurvey)).all())
    body = {"checkpoint_day": 7, "rating": 4} | change
    assert browser("Priya Nair").change("/me/surveys", body).status_code == 422
    assert len(session.scalars(select(PulseSurvey)).all()) == before


def test_documents_come_in_pages(browser):
    joiner = browser("Sneha Iyer")
    everything = joiner.data("/me/resources?limit=100")
    first = joiner.get("/api/me/resources?limit=2").json()
    second = joiner.data("/me/resources?limit=2&offset=2")
    assert first["data"] + second == everything[:4]
    assert first["meta"]["pagination"]["total"] == len(everything)
