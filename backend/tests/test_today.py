"""HR's first page: what needs them today, and a brief that never strays from it."""

import json
import re
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from app.core.access import Actor
from app.models import Escalation, OnboardingAssignment, PulseSurvey, RiskAlert, User
from app.models.enums import (
    AlertStatus,
    EscalationStatus,
    InviteStatus,
    SurveyVisibility,
    TaskParty,
    TaskStatus,
)
from app.services.provisioning import NewJoiner, provision


@pytest.fixture
def hr(browser):
    return browser("Meera Nair")


def _groq(content) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(content)}}]})


def _part(text, fact):
    return {"text": text, "fact": fact}


def _facts(request) -> dict[str, str]:
    prompt = json.loads(request.content)["messages"][1]["content"]
    lines = prompt.split("\n\n")[0].splitlines()[1:]
    return dict(line.split(": ", 1) for line in lines)


def _label(request, words):
    return next(label for label, text in _facts(request).items() if words in text)


TRAINING = ("J1 has not finished mandatory training.", "not finished mandatory training")
SETUP = "Workspace & Systems Setup"


def _write(
    headline="HR needs to approve messages to M1 about J1.", points=None, always=(TRAINING,)
):
    """An AI that answers from the facts it was sent. `points` pairs a sentence with its source."""
    points = [*always, *(points or [("J1 has a step waiting on IT support.", SETUP)])]

    def answer(request):
        return _groq(
            {
                "headline": _part(headline, _label(request, "HR TO DO")),
                "points": [_part(text, _label(request, source)) for text, source in points],
            }
        )

    return answer


def _brief(person):
    response = person.post("/api/hr/today/brief")
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _assignment(session, name) -> OnboardingAssignment:
    return session.scalar(
        select(OnboardingAssignment)
        .join(User, User.id == OnboardingAssignment.employee_id)
        .where(User.full_name == name)
    )


def _low_check_in(session, name, visibility):
    """Makes this joiner's latest answer low, with the given choice of who sees it."""
    joiner = _assignment(session, name)
    survey = session.scalars(
        select(PulseSurvey)
        .where(PulseSurvey.assignment_id == joiner.id)
        .order_by(PulseSurvey.checkpoint_day.desc())
    ).first()
    survey.rating, survey.visibility = 1, visibility
    session.commit()


def test_only_hr_sees_the_page(browser):
    for name in ("Ananya Sharma", "Sneha Iyer"):
        assert browser(name).get("/api/hr/today").status_code == 403


def test_figures_match_the_other_pages(hr):
    today, overview = hr.data("/hr/today"), hr.data("/hr/overview")
    figures = today["figures"]
    assert figures["joiners"] == overview["active_joiners"] == 5
    assert figures["late_steps"] == overview["overdue"]
    assert [figures[b] for b in ("on_track", "at_risk", "delayed")] == [
        overview["bands"][b] for b in ("on_track", "at_risk", "delayed")
    ]
    assert sum(s["late_steps"] for s in today["stuck"]) == overview["overdue"]


def test_who_is_stuck_says_what_is_missing_and_who_must_act(hr):
    today = hr.data("/hr/today")
    first = today["stuck"][0]
    assert first["joiner_name"] == "Sneha Iyer"
    assert first["missing"][0] == "POSH & PII Training"  # Mandatory comes first.
    assert first["training"] == ["POSH & PII Training"]
    assert "Meet Your Buddy & Team Lunch" in first["sessions"]
    assert {"Sneha Iyer", "IT support", "Divya Rao"} <= set(first["waiting_on"])
    assert first["days_late"] > 0
    assert today["figures"]["training_late"] == 1


def test_hr_decisions_come_before_routine_work(hr):
    needs = hr.data("/hr/today")["needs"]
    assert (needs[0]["kind"], needs[0]["joiner_name"]) == ("approval", "Sneha Iyer")
    assert needs[0]["title"] == "Approve 2 messages to Ananya Sharma"
    it = next(n for n in needs if n["kind"] == "step")
    assert it["task_id"] and "Waiting on IT support" in it["detail"]


def test_a_failed_sign_up_email_is_raised_until_they_can_sign_in(hr, session, settings):
    joiner = _assignment(session, "Priya Nair")
    joiner.joining_date = settings.today()
    joiner.employee.invite_status = InviteStatus.FAILED
    joiner.employee.password_hash = None
    session.commit()

    def sign_up():
        return [n for n in hr.data("/hr/today")["needs"] if n["kind"] == "sign_up"]

    (need,) = sign_up()
    assert (need["title"], need["urgent"]) == ("Sign-up email failed", True)
    assert need["detail"] == "Joins today. They cannot sign in yet."
    joining = next(c for c in hr.data("/hr/today")["coming_up"] if c["kind"] == "joins")
    assert joining["ready"] is False and "cannot sign in" in joining["detail"]

    joiner.employee.password_hash = "set"
    session.commit()
    assert sign_up() == []


@pytest.mark.parametrize(("hours", "raised"), [(5, False), (-5, True)])
def test_a_link_is_only_raised_once_it_has_expired(hr, session, settings, hours, raised):
    joiner = _assignment(session, "Priya Nair")
    joiner.joining_date = settings.today() + timedelta(days=2)
    joiner.employee.invite_status = InviteStatus.SENT
    joiner.employee.invite_expires_at = datetime.now(UTC) + timedelta(hours=hours)
    joiner.employee.password_hash = None
    session.commit()
    kinds = {n["kind"] for n in hr.data("/hr/today")["needs"]}
    assert ("sign_up" in kinds) is raised


def test_the_page_has_a_brief_before_any_ai_is_asked(ai):
    hr, sent = ai("Meera Nair", _write())
    brief = hr.data("/hr/today")["brief"]
    assert (brief["source"], brief["degraded"]) == ("fallback", True)
    assert "Sneha Iyer" in brief["headline"]
    assert any("POSH & PII Training" in p for p in brief["points"])
    assert sent == []


def test_ai_reads_todays_facts_without_names_and_is_asked_once(ai):
    hr, sent = ai("Meera Nair", _write())
    brief = _brief(hr)
    assert brief["headline"] == "HR needs to approve messages to Ananya Sharma about Sneha Iyer."
    assert brief["points"][0] == "Sneha Iyer has not finished mandatory training."
    assert (brief["source"], brief["degraded"]) == ("groq", False)
    assert len(brief["citations"]) == 3
    assert not any("HR TO DO" in c["text"] for c in brief["citations"])
    assert brief["citations"][1]["text"].startswith("Sneha Iyer has not finished")
    text = sent[0].content.decode()
    for fact in ("Today is", "HR TO DO", "POSH", "missed time with their manager or buddy"):
        assert fact in text
    for private in ("Sneha", "Iyer", "Ananya", "Divya", "@", "/5"):
        assert private not in text
    # Nothing has changed, so the same brief is used again, on the page too.
    assert _brief(hr) == brief == hr.data("/hr/today")["brief"]
    assert len(sent) == 1


def test_new_facts_get_a_new_brief(ai, session):
    hr, sent = ai("Meera Nair", _write())
    _brief(hr)
    before = hr.data("/hr/today")["version"]
    _assignment(session, "Kabir Malhotra").buddy_id = None
    session.commit()
    after = hr.data("/hr/today")
    assert after["version"] != before and after["brief"]["source"] == "fallback"
    _brief(hr)
    assert len(sent) == 2


@pytest.mark.parametrize(
    "points",
    [
        [("J9 is stuck.", SETUP)],
        [("J2 is waiting on IT support.", SETUP)],
        [("There are 777 late steps.", SETUP)],
        [("J1 has seventy or seven late steps.", SETUP)],
        [("J1 is late and she needs help.", SETUP)],
        [("J1 is waiting on their buddy.", SETUP)],
        [("See https://invented.example", SETUP)],
        [("J1 should finish within the week.", SETUP)],
        [("J1 is late. " * 30, SETUP)],
    ],
    ids=[
        "unknown person",
        "wrong person",
        "number",
        "number word",
        "pronoun",
        "wrong owner",
        "link",
        "deadline",
        "too long",
    ],
)
def test_a_brief_that_strays_from_the_facts_is_replaced(ai, points):
    hr, _ = ai("Meera Nair", _write(points=points))
    assert _brief(hr)["source"] == "fallback"


def test_a_number_must_belong_to_the_fact_it_is_said_about(ai):
    """The late setup step has its own number of days, which is not true of the training."""

    def mixed(request):
        facts = _facts(request)
        late = facts[_label(request, SETUP)].rsplit(", ", 1)[1]
        assert late not in facts[_label(request, TRAINING[1])]
        wrong = (f"J1's mandatory training is {late}", TRAINING[1])
        return _write(always=(wrong,))(request)

    hr, _ = ai("Meera Nair", mixed)
    assert _brief(hr)["source"] == "fallback"


def test_a_repeated_fact_is_shown_once(ai):
    again = [("HR needs to approve messages.", "HR TO DO"), (*TRAINING,)]
    hr, _ = ai("Meera Nair", _write(points=again))
    brief = _brief(hr)
    assert brief["source"] == "groq"
    assert brief["points"] == ["Sneha Iyer has not finished mandatory training."]


def test_late_mandatory_training_may_not_be_left_out(ai):
    hr, _ = ai("Meera Nair", _write(always=()))
    assert _brief(hr)["source"] == "fallback"


def test_the_headline_is_the_most_urgent_thing(ai):
    def buried(request):
        draft = json.loads(_write()(request).json()["choices"][0]["message"]["content"])
        draft["headline"], draft["points"][1] = draft["points"][1], draft["headline"]
        return _groq(draft)

    hr, _ = ai("Meera Nair", buried)
    assert _brief(hr)["source"] == "fallback"


@pytest.mark.parametrize("status", [429, 500, 401])
def test_the_brief_still_works_when_ai_is_down(ai, status):
    hr, sent = ai("Meera Nair", lambda r: httpx.Response(status, json={}))
    brief = _brief(hr)
    assert (brief["source"], brief["degraded"]) == ("fallback", True)
    assert brief["headline"] and brief["points"]
    asked = len(sent)
    _brief(hr)
    assert len(sent) > asked  # A basic brief is not kept, so the AI gets another chance.


def test_a_confidential_answer_reaches_hr_but_never_the_ai(ai, session):
    hr, sent = ai("Meera Nair", _write())
    _low_check_in(session, "Kabir Malhotra", SurveyVisibility.HR_CONFIDENTIAL)
    first = hr.data("/hr/today")["needs"][0]
    assert (first["kind"], first["confidential"]) == ("check_in", True)
    assert first["joiner_name"] == "Kabir Malhotra"
    _brief(hr)
    facts = json.loads(sent[0].content)["messages"][1]["content"].lower()
    for hint in ("confiden", "check-in shared", "manager has not been told", " low"):
        assert hint not in facts


def test_a_private_low_answer_shows_nowhere(hr, session):
    before = hr.data("/hr/today")
    _low_check_in(session, "Kabir Malhotra", SurveyVisibility.PRIVATE)
    after = hr.data("/hr/today")
    assert {k: after[k] for k in ("figures", "needs", "stuck", "coming_up", "version")} == {
        k: before[k] for k in ("figures", "needs", "stuck", "coming_up", "version")
    }


def test_someone_at_risk_without_late_steps_is_not_missed(hr, session, settings):
    """An unanswered link request is a problem even before anything is late."""
    joiner = _assignment(session, "Kabir Malhotra")
    task = next(t for t in joiner.tasks if t.completed_at is None and t.definition.is_dynamic_slot)
    task.external_link = None
    task.link_requested_at = datetime.now(UTC) - timedelta(days=3)
    for each in joiner.tasks:
        if each.completed_at is None:
            each.due_date = settings.today() + timedelta(days=30)
    session.commit()
    found = {s["joiner_name"]: s for s in hr.data("/hr/today")["stuck"]}["Kabir Malhotra"]
    assert (found["late_steps"], found["missing"]) == (0, [])
    assert "A link request is unanswered" in found["notes"]
    assert found["waiting_on"] == [joiner.manager.full_name]


def test_a_sent_message_without_a_result_comes_back(ai, session):
    hr, sent = ai("Meera Nair", _write())
    hr.data("/hr/today")  # Raises the messages.
    joiner = _assignment(session, "Sneha Iyer")
    items = session.scalars(select(Escalation).where(Escalation.assignment_id == joiner.id)).all()
    assert items
    for item in items:
        item.status = EscalationStatus.SENT
        item.sent_at = datetime.now(UTC) - timedelta(days=1)
    session.commit()

    def waiting():
        return [n for n in hr.data("/hr/today")["needs"] if n["kind"] == "follow_up"]

    assert waiting() == []
    for item in items:
        item.sent_at = datetime.now(UTC) - timedelta(days=4)
    session.commit()
    first = waiting()[0]
    assert first["title"] == "Message to Ananya Sharma has no result yet"
    assert first["detail"].startswith("Sent 4 days ago.")
    _brief(hr)
    assert any("has no result yet" in fact for fact in _facts(sent[0]).values())


def test_an_alert_the_manager_ignored_is_raised(hr, session):
    hr.data("/hr/today")
    joiner = _assignment(session, "Sneha Iyer")
    alert = session.scalar(select(RiskAlert).where(RiskAlert.assignment_id == joiner.id))
    alert.status, alert.created_at = AlertStatus.OPEN, datetime.now(UTC) - timedelta(days=5)
    session.commit()
    (need,) = [n for n in hr.data("/hr/today")["needs"] if n["kind"] == "reminder"]
    assert need["title"] == "Remind Ananya Sharma about an alert"
    assert need["detail"] == "No response for 5 days."


def test_the_brief_counts_people_when_there_are_too_many_to_name(ai, session, settings):
    hr, sent = ai("Meera Nair", _write())
    late = settings.today() - timedelta(days=6)
    for joiner in session.scalars(select(OnboardingAssignment)):
        for task in joiner.tasks:
            if task.definition.is_compliance:
                task.completed_at, task.status, task.due_date = None, TaskStatus.NOT_STARTED, late
    session.commit()
    today = hr.data("/hr/today")
    many = f"{today['figures']['training_late']} joiners are late on mandatory training"
    assert any(p.startswith(many) for p in today["brief"]["points"])
    _brief(hr)
    assert any(many in fact for fact in _facts(sent[0]).values())


def test_a_joiners_late_steps_share_one_row(hr, session, settings):
    joiner = _assignment(session, "Kabir Malhotra")
    steps = [t for t in joiner.tasks if t.definition.responsible == TaskParty.IT][:1]
    steps += [t for t in joiner.tasks if t.definition.responsible == TaskParty.HR][:2]
    for days_late, task in enumerate(steps, start=1):
        task.status, task.completed_at = TaskStatus.NOT_STARTED, None
        task.due_date = settings.today() - timedelta(days=days_late)
    session.commit()
    needs = hr.data("/hr/today")["needs"]
    found = [n for n in needs if (n["kind"], n["joiner_name"]) == ("step", "Kabir Malhotra")]
    assert [n["detail"] for n in found] == [
        "Waiting on HR, 3 days late.",
        "Waiting on IT support, 1 day late.",
    ]
    assert found[0]["title"] == f"{steps[2].definition.title} and 1 more"
    assert found[0]["task_id"] == str(steps[2].id)


def test_many_joiners_and_two_with_one_name(ai, session, settings):
    """Everyone keeps a label, so nobody is mixed up or missing however many there are."""

    def about_the_last(request):
        fact, text = next((k, v) for k, v in _facts(request).items() if "cannot sign in" in v)
        person = re.search(r"J\d+", text)[0]
        training = _label(request, "not finished mandatory training")
        return _groq(
            {
                "headline": _part(f"{person} cannot sign in.", fact),
                "points": [_part("Mandatory training is late.", training)],
            }
        )

    hr, sent = ai("Meera Nair", about_the_last)
    actor = Actor.from_user(session.scalar(select(User).where(User.full_name == "Meera Nair")))
    base = _assignment(session, "Priya Nair")
    for n in range(35):
        details = NewJoiner(
            full_name="Priya Nair",
            email=f"many{n}@example.com",
            department_id=base.employee.department_id,
            template_key=base.template.key,
            manager_id=base.manager_id,
            joining_date=settings.today() + timedelta(days=1 if n == 34 else 20),
        )
        provision(session, actor, details)
    session.commit()
    today = hr.data("/hr/today")
    assert today["figures"]["joiners"] == 40
    brief = _brief(hr)
    assert (brief["source"], brief["headline"]) == ("groq", "Priya Nair cannot sign in.")
    assert "Priya" not in sent[0].content.decode()
