"""HR's queue: what enters it, who may see it, and that only a person can act on it."""

import json
import re
import uuid

import httpx
import pytest
from sqlalchemy import func, select

from app.models import AuditLog, Escalation, HrManagerNote, PulseSurvey, User
from app.models.enums import SurveyVisibility, TaskStatus

SECRET = "SECRET words about my manager"


@pytest.fixture
def hr(browser):
    return browser("Meera Nair")


@pytest.fixture
def low_answer(session, assignment):
    """Sneha answered Day 14 with a low rating."""

    def add(visibility):
        joiner = assignment("Sneha Iyer")
        survey = PulseSurvey(checkpoint_day=14, rating=1, comment=SECRET, visibility=visibility)
        joiner.surveys.append(survey)
        session.commit()
        return joiner.id, survey.id

    return add


def _queue(hr, status="pending", **filters):
    extra = "".join(f"&{k}={v}" for k, v in filters.items())
    return hr.data(f"/hr/escalations?status={status}&limit=100{extra}")


def _item(hr, kind, status="pending", name="Sneha Iyer"):
    return next(i for i in _queue(hr, status, kind=kind) if i["joiner_name"] == name)


def _actions(session, item_id):
    return list(session.scalars(select(AuditLog.action).where(AuditLog.entity_id == item_id)))


# Access


def test_every_hr_route_refuses_everyone_else(browser):
    """Reads the real route list, so a new HR route can never be forgotten here."""
    manager, joiner, visitor = browser("Ananya Sharma"), browser("Sneha Iyer"), browser()
    routes = [
        (method, re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000000", path))
        for path, methods in manager.app.openapi()["paths"].items()
        if path.startswith("/api/hr")
        for method in methods
    ]
    assert len(routes) > 30
    for method, path in routes:
        call = {"headers": {"Idempotency-Key": "k" * 12}, "json": {}}
        for person, expected in ((manager, 403), (joiner, 403), (visitor, 401)):
            answer = person.request(method.upper(), path, **call)
            assert answer.status_code == expected, (method, path)


# What enters the queue


def test_late_mandatory_training_enters_the_queue_once(hr, session):
    item = _item(hr, "compliance_overdue")
    assert item["reason"] == "Mandatory training overdue: POSH & PII Training"
    assert (item["tasks"], item["severity"]) == (["POSH & PII Training"], "high")
    assert (item["send_to"], item["requires_human_approval"]) == ("joiner", True)
    count = session.scalar(select(func.count()).select_from(Escalation))
    for path in ("overview", "escalations", "joiners"):
        hr.data(f"/hr/{path}")
    assert session.scalar(select(func.count()).select_from(Escalation)) == count
    # Nothing was sent to anyone by itself.
    assert session.scalar(select(func.count()).select_from(HrManagerNote)) == 0


def test_a_step_becoming_late_is_logged_once_by_the_system(hr, session, task):
    late = task("Sneha Iyer", "posh_pii_training").id
    for _ in range(2):
        hr.data("/hr/overview")
    logs = session.scalars(
        select(AuditLog).where(AuditLog.entity_id == late, AuditLog.action == "became_overdue")
    ).all()
    assert [(e.actor_id, e.actor_role) for e in logs] == [(None, "system")]


def test_finished_work_closes_its_item(hr, session, task):
    item = _item(hr, "compliance_overdue")
    training = task("Sneha Iyer", "posh_pii_training")
    training.status, training.completed_at = TaskStatus.COMPLETED, func.now()
    session.commit()
    assert item["id"] in {i["id"] for i in _queue(hr, "resolved")}
    # Both are saved at the same moment here, so their order says nothing.
    assert sorted(_actions(session, item["id"])) == ["open", "resolve"]


def test_a_dismissed_item_does_not_return(hr, session):
    item = _item(hr, "compliance_overdue")
    path = f"/hr/escalations/{item['id']}/dismiss"
    assert hr.change(path, {}).status_code == 422  # It needs a reason.
    assert hr.change(path, {"note": "Booked for Friday"}).status_code == 200
    assert _queue(hr, "dismissed")[0]["resolution"] == "Booked for Friday"
    assert not [i for i in _queue(hr, kind="compliance_overdue")]


# HR decides


def _to_manager(hr, status="pending"):
    items = _queue(hr, status, kind="work_overdue")
    return next(i for i in items if (i["joiner_name"], i["send_to"]) == ("Sneha Iyer", "manager"))


def test_approving_sends_the_edited_message_to_the_manager(hr, browser, session, assignment):
    assignment("Sneha Iyer").buddy_id = None  # So one late step waits on the manager.
    session.commit()
    item = _to_manager(hr)
    path = f"/hr/escalations/{item['id']}"
    assert hr.change(f"{path}/message", {"message": "First edit"}).status_code == 200
    assert _to_manager(hr)["message"] == "First edit"
    assert hr.change(f"{path}/approve", {"message": "Please help Sneha."}).status_code == 200
    notes = browser("Ananya Sharma").data("/manager/notes")
    assert [n["body"] for n in notes] == ["Please help Sneha."]
    assert browser("Rahul Verma").data("/manager/notes") == []
    sent = _to_manager(hr, "sent")
    assert (sent["decided_by"], sent["source"]) == ("Meera Nair", "hr")
    # It was decided once, so it cannot be sent again or dismissed.
    for step, body in (("approve", {"message": "x"}), ("dismiss", {"note": "x"})):
        assert hr.change(f"{path}/{step}", body).status_code == 409
    assert hr.change(f"{path}/resolve", {"note": "Training done"}).status_code == 200
    assert _actions(session, item["id"]) == ["open", "edit", "approve", "resolve"]


def test_hr_can_raise_an_item_by_hand(hr, assignment):
    joiner = assignment("Kabir Malhotra").id
    body = {"reason": "Laptop delayed", "message": "Could you check the laptop?"}
    assert hr.change(f"/hr/joiners/{joiner}/escalations", body).status_code == 200
    item = _item(hr, "raised_by_hr", name="Kabir Malhotra")
    assert (item["reason"], item["status"]) == ("Laptop delayed", "pending")


# Check-ins


def test_a_shared_low_check_in_shows_its_rating(hr, low_answer):
    joiner, _ = low_answer(SurveyVisibility.SHARE_WITH_HR)
    item = _item(hr, "low_check_in")
    assert (item["reason"], item["confidential"]) == ("Day 14 check-in score: 1/5", False)
    answer = next(
        c for c in hr.data(f"/hr/joiners/{joiner}")["check_ins"] if c["checkpoint_day"] == 14
    )
    assert (answer["rating"], answer["comment"]) == (1, SECRET)
    assert hr.data("/hr/overview")["pulse_alerts"] == 1


def test_a_private_low_check_in_only_shows_as_submitted(hr, low_answer):
    joiner, survey = low_answer(SurveyVisibility.PRIVATE)
    assert _queue(hr, kind="low_check_in") == []
    detail = hr.data(f"/hr/joiners/{joiner}")
    answer = next(c for c in detail["check_ins"] if c["checkpoint_day"] == 14)
    assert (answer["state"], answer["visibility"]) == ("submitted", "private")
    assert (answer["rating"], answer["comment"], answer["blocker_tag"]) == (None, None, None)
    assert "SECRET" not in json.dumps(detail)
    assert hr.post(f"/api/hr/joiners/{joiner}/check-ins/{survey}/open").status_code == 404


def test_opening_a_confidential_answer_is_recorded(hr, session, low_answer):
    joiner, survey = low_answer(SurveyVisibility.HR_CONFIDENTIAL)
    text = json.dumps([hr.data(f"/hr/joiners/{joiner}"), _queue(hr), hr.data("/hr/overview")])
    assert "SECRET" not in text and "1/5" not in text
    assert "CONFIDENTIAL_VIEWED_BY_HR" not in _actions(session, survey)
    opened = hr.post(f"/api/hr/joiners/{joiner}/check-ins/{survey}/open").json()["data"]
    assert (opened["rating"], opened["comment"]) == (1, SECRET)
    log = session.scalars(select(AuditLog).where(AuditLog.entity_id == survey)).all()[-1]
    viewer = session.scalars(select(User).where(User.full_name == "Meera Nair")).one()
    assert (log.action, log.actor_id) == ("CONFIDENTIAL_VIEWED_BY_HR", viewer.id)
    logs = session.scalars(select(AuditLog)).all()
    assert "SECRET" not in str([(e.before, e.after, e.reason) for e in logs])


def test_a_confidential_item_never_reaches_the_manager(hr, browser, session, low_answer):
    manager = browser("Ananya Sharma")
    joiner = str(_item(hr, "compliance_overdue")["assignment_id"])

    def seen():
        paths = ("joiners", "actions", "alerts", "notes", f"joiners/{joiner}")
        return [manager.data(f"/manager/{p}") for p in paths]

    seen()
    before = seen()
    low_answer(SurveyVisibility.HR_CONFIDENTIAL)
    item = _item(hr, "low_check_in")
    assert (item["confidential"], item["send_to"]) == (True, "joiner")
    path = f"/hr/escalations/{item['id']}"
    assert hr.change(f"{path}/approve", {"message": "Can we talk on Friday?"}).status_code == 200
    assert hr.change(f"{path}/resolve", {"note": "We spoke"}).status_code == 200
    assert seen() == before
    assert session.scalar(select(func.count()).select_from(HrManagerNote)) == 0
    assert _actions(session, item["id"]) == ["open", "approve", "CONFIDENTIAL_RESOLVED"]

    notes = browser("Sneha Iyer").data("/me/support")["hr_notes"]
    assert [(n["body"], n["confidential"]) for n in notes] == [("Can we talk on Friday?", True)]
    assert "Can we talk" not in json.dumps(browser("Divya Rao").data("/mentoring"))


def test_the_joiner_hears_nothing_until_hr_approves(hr, browser, low_answer):
    low_answer(SurveyVisibility.HR_CONFIDENTIAL)
    _item(hr, "low_check_in")
    assert browser("Sneha Iyer").data("/me/support")["hr_notes"] == []


# AI drafts


def _groq(message, evidence=("F1",)):
    content = json.dumps({"message": message, "evidence": list(evidence)})
    return lambda _: httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_ai_words_a_draft_and_nothing_is_saved(ai, assignment, session, low_answer):
    low_answer(SurveyVisibility.HR_CONFIDENTIAL)
    message = (
        "You still have POSH & PII Training and People Operations Training to finish, and both are "
        "late. Could you make time this week?"
    )
    hr, sent = ai("Meera Nair", _groq(message))
    path = f"/api/hr/joiners/{assignment('Sneha Iyer').id}/escalation-draft?send_to=joiner"
    draft = hr.post(path).json()["data"]
    assert draft["message"].startswith("You still have POSH & PII Training")
    assert (draft["source"], draft["degraded"]) == ("groq", False)
    prompt = sent[0].content.decode()
    for private in ("Sneha", "Iyer", "Ananya", "SECRET", "check-in", "survey", "Survey"):
        assert private not in prompt
    assert session.scalar(select(func.count()).select_from(Escalation)) == 0


@pytest.mark.parametrize(
    "handler",
    [
        lambda _: httpx.Response(429),
        lambda _: httpx.Response(200, text="not json"),
        _groq("You failed and will face disciplinary action."),
        _groq("You have 99 late steps."),
        _groq("You have training to finish.", ["F77"]),
        _groq("J1 has training to finish."),
        None,
    ],
)
def test_a_bad_or_missing_ai_answer_falls_back_to_rules(ai, assignment, handler):
    hr, _ = ai("Meera Nair", handler)
    path = f"/api/hr/joiners/{assignment('Sneha Iyer').id}/escalation-draft?send_to=joiner"
    draft = hr.post(path).json()["data"]
    assert (draft["source"], draft["degraded"]) == ("fallback", True)
    assert draft["message"].startswith("Hello Sneha, POSH & PII Training")


# What HR may guess


def _hr_sees(hr, name):
    row = next(j for j in hr.data("/hr/joiners") if j["full_name"] == name)
    detail = hr.data(f"/hr/joiners/{row['assignment_id']}")
    entries = [(h["action"], h["task_title"], h["who"]) for h in detail["history"]]
    keep = ("band", "signals", "alert_status", "overdue")
    cards = hr.data("/hr/messages?limit=100")
    notes = [p for c in cards for p in c["parts"] if p["joiner_name"] == name]
    items = [i["reason"] for i in detail["escalations"]]
    return {k: detail[k] for k in keep} | {"history": entries, "notes": notes, "items": items}


@pytest.mark.parametrize("rating", [1, 3])
def test_an_unnamed_low_answer_looks_the_same_as_a_good_one(
    hr, browser, session, assignment, rating
):
    """Nobody is alerted, so neither HR nor the manager can tell that it was low."""
    joiner = assignment("Kabir Malhotra")
    for survey in list(joiner.surveys):
        session.delete(survey)
    session.commit()
    _hr_sees(hr, "Kabir Malhotra")

    def answer(value):
        body = {"checkpoint_day": 14, "rating": value, "comment": SECRET}
        body["visibility"] = "anonymous"
        assert browser("Kabir Malhotra").change("/me/surveys", body).status_code == 200
        seen = _hr_sees(hr, "Kabir Malhotra")
        alerts = browser("Vikram Singh").data("/manager/alerts")
        assert alerts == []
        session.expire_all()
        session.delete(joiner.surveys[-1])
        session.commit()
        return seen

    good = answer(5)
    low = answer(rating)
    good["history"] = [h for h in good["history"] if h[1] != "Day 14 check-in"]
    low["history"] = [h for h in low["history"] if h[1] != "Day 14 check-in"]
    assert low == good


# Private messages from the joiner


def _write(browser, text=SECRET, name="Sneha Iyer"):
    return browser(name).change("/me/hr-messages", {"message": text})


def test_a_joiner_can_write_to_hr_on_any_day(hr, browser, session):
    assert _write(browser).status_code == 200
    item = _item(hr, "joiner_message")
    assert (item["confidential"], item["send_to"], item["severity"]) == (True, "joiner", "high")
    everywhere = [_queue(hr), hr.data("/hr/today"), hr.data(f"/hr/joiners/{item['assignment_id']}")]
    assert "SECRET" not in json.dumps(everywhere)
    need = everywhere[1]["needs"][0]
    assert (need["kind"], need["confidential"], need["urgent"]) == ("message", True, True)

    opened = hr.post(f"/api/hr/escalations/{item['id']}/open").json()["data"]
    assert opened == {"body": SECRET}
    assert _actions(session, item["id"]) == ["write_to_hr", "CONFIDENTIAL_VIEWED_BY_HR"]
    logs = session.scalars(select(AuditLog)).all()
    assert "SECRET" not in str([(e.before, e.after, e.reason) for e in logs])


def test_the_joiner_sees_their_message_and_who_answered(hr, browser):
    _write(browser)
    mine = browser("Sneha Iyer").data("/me/support")["hr_messages"][0]
    assert (mine["body"], mine["reply"], mine["closed"]) == (SECRET, None, False)
    path = f"/hr/escalations/{_item(hr, 'joiner_message')['id']}"
    assert hr.change(f"{path}/approve", {"message": "Can we talk on Friday?"}).status_code == 200
    support = browser("Sneha Iyer").data("/me/support")
    mine = support["hr_messages"][0]
    assert (mine["reply"], mine["replied_by"]) == ("Can we talk on Friday?", "Meera Nair")
    assert support["hr_notes"] == []
    assert browser("Aarav Mehta").data("/me/support")["hr_messages"] == []


def test_a_private_message_never_reaches_the_manager(hr, browser):
    manager = browser("Ananya Sharma")
    joiner = _item(hr, "compliance_overdue")["assignment_id"]

    def seen():
        paths = ("joiners", "actions", "alerts", "notes", f"joiners/{joiner}")
        return [manager.data(f"/manager/{p}") for p in paths]

    seen()
    before = seen()
    _write(browser)
    item = _item(hr, "joiner_message")
    hr.change(f"/hr/escalations/{item['id']}/approve", {"message": "Can we talk?"})
    hr.change(f"/hr/escalations/{item['id']}/resolve", {"note": "We spoke"})
    assert seen() == before
    assert "Can we talk" not in json.dumps(browser("Divya Rao").data("/mentoring"))
    for name in ("Ananya Sharma", "Divya Rao", "Sneha Iyer"):
        assert browser(name).post(f"/api/hr/escalations/{item['id']}/open").status_code == 403


def test_private_messages_have_limits(hr, browser):
    for text in ("", "   ", "x" * 2001):
        assert _write(browser, text).status_code == 422
    for number in range(5):
        assert _write(browser, f"Message {number}").status_code == 200
    assert _write(browser).status_code == 409
    item = _item(hr, "joiner_message")
    hr.change(f"/hr/escalations/{item['id']}/dismiss", {"note": "Answered in person"})
    assert _write(browser).status_code == 200
    # Only joiners have a plan to write about, and only a joiner's message can be opened.
    assert _write(browser, name="Rahul Verma").status_code in (403, 404)
    other = _item(hr, "compliance_overdue")["id"]
    assert hr.post(f"/api/hr/escalations/{other}/open").status_code == 404


def test_the_sender_stays_named_after_someone_else_closes_it(hr, session):
    item = _item(hr, "compliance_overdue")
    assert item["sent_by"] is None
    hr.change(f"/hr/escalations/{item['id']}/approve", {"message": "Please help"})
    assert _item(hr, "compliance_overdue", "sent")["sent_by"] == "Meera Nair"
    row = session.get(Escalation, uuid.UUID(item["id"]))
    row.decided_by = session.scalar(select(User.id).where(User.full_name == "Ananya Sharma"))
    session.commit()
    assert _item(hr, "compliance_overdue", "sent")["sent_by"] == "Meera Nair"
