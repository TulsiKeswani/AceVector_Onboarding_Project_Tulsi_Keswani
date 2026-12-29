"""A message or reminder about a late step reaches the person it waits on, and nobody else."""

import json
from datetime import UTC, datetime

import httpx
import pytest

from app.models.enums import TaskStatus

JOINERS = ("Aarav Mehta", "Priya Nair", "Rohan Gupta", "Sneha Iyer", "Kabir Malhotra")


@pytest.fixture
def hr(browser):
    return browser("Meera Nair")


@pytest.fixture
def detail(hr, assignment):
    return lambda name: hr.data(f"/hr/joiners/{assignment(name).id}")


def _late(found):
    return {t["title"]: t["waiting_on"] for t in found["tasks"] if t["is_overdue"]}


def _drafts(found, party=None):
    return [
        e
        for e in found["escalations"]
        if e["status"] == "pending" and party in (None, e["send_to"])
    ]


def _no_time(session, *steps):
    """Nobody has set a time for these sessions, so they wait on whoever plans them."""
    for step in steps:
        step.session_at = step.session_place = None
    session.commit()


@pytest.mark.parametrize("name", JOINERS)
def test_every_draft_names_only_what_waits_on_its_reader(detail, name):
    found = detail(name)
    late = _late(found)
    people = {
        "joiner": found["full_name"],
        "manager": found["manager_name"],
        "buddy": found["buddy_name"],
    }
    for draft in _drafts(found):
        assert draft["send_to_name"] == people[draft["send_to"]]
        assert draft["tasks"]
        assert {late[title] for title in draft["tasks"]} == {draft["send_to"]}
        others = [title for title, party in late.items() if party != draft["send_to"]]
        assert not [title for title in others if title in draft["message"]]


def test_each_person_gets_their_own_message(detail):
    found = detail("Sneha Iyer")
    assert {(e["kind"], e["send_to"], *e["tasks"]) for e in _drafts(found)} == {
        ("compliance_overdue", "joiner", "POSH & PII Training"),
        ("work_overdue", "joiner", "People Operations Training"),
        ("work_overdue", "buddy", "Meet Your Buddy & Team Lunch"),
    }
    # What waits on HR and IT is HR's own work, so there is nobody to write to.
    assert {"hr", "it"} <= set(_late(found).values())


def test_training_that_hr_has_not_planned_is_not_put_on_anyone_else(hr, detail, session, task):
    _no_time(session, task("Sneha Iyer", "posh_pii_training"))
    found = detail("Sneha Iyer")
    assert _late(found)["POSH & PII Training"] == "hr"
    assert not [e for e in _drafts(found) if "POSH" in e["message"]]
    notes = hr.data("/hr/suggested-notes")
    assert not [n for n in notes if "POSH" in n["draft"]]
    needs = hr.data("/hr/today")["needs"]
    assert any(n["kind"] == "session" and "POSH" in n["title"] for n in needs)


def test_a_draft_closes_when_the_step_moves_to_someone_else(hr, detail, session, task):
    training = task("Sneha Iyer", "posh_pii_training")
    draft = next(e for e in _drafts(detail("Sneha Iyer")) if e["kind"] == "compliance_overdue")
    _no_time(session, training)
    # Even from a page that was open before, it does not go to the wrong person.
    answer = hr.change(f"/hr/escalations/{draft['id']}/approve", {"message": draft["message"]})
    assert answer.status_code == 409
    assert "no longer waiting on Sneha Iyer" in answer.json()["error"]["message"]
    closed = next(e for e in detail("Sneha Iyer")["escalations"] if e["id"] == draft["id"])
    assert (closed["status"], closed["sent_at"]) == ("resolved", None)
    assert closed["resolution"] == "This is no longer waiting on Sneha Iyer."


def test_a_draft_follows_the_steps_until_hr_edits_it(hr, detail, session, task):
    """One of two steps is finished, so the message stops asking for it."""
    training = task("Sneha Iyer", "job_training")
    training.assignment.buddy_id = None  # The manager stands in for the buddy.
    _no_time(session, training)
    (draft,) = _drafts(detail("Sneha Iyer"), "manager")
    assert len(draft["tasks"]) == 2 and training.definition.title in draft["message"]

    def finish(step):
        step.status, step.completed_at = TaskStatus.COMPLETED, datetime.now(UTC)
        session.commit()
        return next(e for e in detail("Sneha Iyer")["escalations"] if e["id"] == draft["id"])

    now = finish(training)
    assert now["tasks"] == ["Meet Your Buddy & Team Lunch"]
    assert training.definition.title not in now["message"]


def _approve(hr, draft, text):
    path = f"/hr/escalations/{draft['id']}/approve"
    assert hr.change(path, {"message": text}).status_code == 200


def test_the_buddy_reads_theirs_and_nobody_else_does(hr, browser, detail, session, assignment):
    found = detail("Sneha Iyer")
    _approve(hr, _drafts(found, "buddy")[0], "Please set a lunch date.")

    def seen(name):
        joiners = browser(name).data("/mentoring")["joiners"]
        return [m["body"] for j in joiners for m in j["from_hr"] if j["full_name"] == "Sneha Iyer"]

    assert seen(found["buddy_name"]) == ["Please set a lunch date."]
    assert browser("Ananya Sharma").data("/manager/notes") == []
    assert browser("Sneha Iyer").data("/me/support")["hr_notes"] == []
    # A later buddy does not get what was written to the one before.
    joiner, other = assignment("Sneha Iyer"), assignment("Priya Nair").buddy
    assert joiner.buddy_id != other.id
    joiner.buddy_id = other.id
    session.commit()
    assert seen(other.full_name) == []


def test_the_joiner_reads_theirs_and_the_manager_does_not(hr, browser, detail):
    draft = next(e for e in _drafts(detail("Sneha Iyer"), "joiner") if "POSH" in e["message"])
    _approve(hr, draft, "Please finish POSH.")
    joiner = browser("Sneha Iyer")
    note = joiner.data("/me/support")["hr_notes"][0]
    assert (note["body"], note["confidential"]) == ("Please finish POSH.", False)
    assert "Please finish POSH." in [n["detail"] for n in joiner.data("/me/new")]
    assert browser("Ananya Sharma").data("/manager/notes") == []


def test_hr_can_only_write_to_someone_a_step_waits_on(hr, detail, assignment):
    joiner = assignment("Sneha Iyer").id
    parties = [r["party"] for r in detail("Sneha Iyer")["can_write_to"]]
    assert parties == ["joiner", "buddy"]
    body = {"reason": "Late", "message": "Please look at this."}
    for party in ("manager", "hr", "it"):
        answer = hr.change(f"/hr/joiners/{joiner}/escalations", body | {"send_to": party})
        assert answer.status_code == 422, party
        draft = hr.post(f"/api/hr/joiners/{joiner}/escalation-draft?send_to={party}")
        assert draft.status_code == 422, party
    assert (
        hr.change(f"/hr/joiners/{joiner}/escalations", body | {"send_to": "buddy"}).status_code
        == 200
    )
    raised = next(e for e in detail("Sneha Iyer")["escalations"] if e["kind"] == "raised_by_hr")
    assert (raised["send_to"], raised["tasks"]) == ("buddy", ["Meet Your Buddy & Team Lunch"])


def test_the_ai_only_hears_about_the_readers_steps(ai, assignment):
    content = json.dumps(
        {
            "message": "Hi, J1 is waiting on you for Meet Your Buddy & Team Lunch.",
            "evidence": ["F1"],
        }
    )
    reply = {"choices": [{"message": {"content": content}}]}
    hr, sent = ai("Meera Nair", lambda _: httpx.Response(200, json=reply))
    path = f"/api/hr/joiners/{assignment('Sneha Iyer').id}/escalation-draft"
    draft = hr.post(f"{path}?send_to=buddy").json()["data"]
    assert draft["message"] == "Sneha Iyer is waiting on you for Meet Your Buddy & Team Lunch."
    assert draft["evidence"][0].endswith("is waiting on their buddy.")
    prompt = sent[0].content.decode()
    assert "Team Lunch" in prompt and "the buddy of a new joiner" in prompt
    for other in ("POSH", "Workspace", "Orientation", "People Operations Training"):
        assert other not in prompt


def test_without_a_buddy_the_manager_is_told(detail, session, assignment):
    assignment("Priya Nair").buddy_id = None
    session.commit()
    found = detail("Priya Nair")
    assert _late(found)["Meet Your Buddy & Team Lunch"] == "manager"
    assert [r["party"] for r in found["can_write_to"]] == ["manager"]
    assert not _drafts(found, "buddy")


def test_a_reminder_is_not_shown_to_whoever_acts_next(browser, session, task):
    lunch = task("Sneha Iyer", "meet_buddy_team")
    manager, buddy = browser("Ananya Sharma"), lunch.assignment.buddy.full_name
    lunch.session_at = lunch.session_place = None
    session.commit()
    assert manager.change(f"/tasks/{lunch.id}/remind").status_code == 200

    def reminded():
        joiners = browser(buddy).data("/mentoring")["joiners"]
        tasks = [t for j in joiners for t in j["tasks"] if t["id"] == str(lunch.id)]
        return tasks[0]["reminded_at"] is not None

    assert reminded()
    session.refresh(lunch)
    assert lunch.reminded_party == "buddy"
    lunch.reminded_party = "hr"  # The step waited on HR then, and waits on the buddy now.
    session.commit()
    assert not reminded()
    # The buddy was never reminded, so that can still be done today.
    assert manager.change(f"/tasks/{lunch.id}/remind").status_code == 200
    assert reminded()
