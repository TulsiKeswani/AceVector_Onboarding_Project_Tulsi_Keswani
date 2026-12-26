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


TOPICS = ("where", "cause", "training", "outlook")


def _prompt(request) -> str:
    return json.loads(request.content)["messages"][1]["content"]


def _facts(request, topic) -> dict[str, str]:
    lines = next(p for p in _prompt(request).split("\n\n") if p.startswith(topic.upper()))
    return dict(line.split(": ", 1) for line in lines.splitlines()[1:])


def _write(**changed):
    """An AI that repeats the first fact of each topic, or says what a test gives it instead."""

    def answer(request):
        first = {topic: next(iter(_facts(request, topic).items())) for topic in TOPICS}
        return _groq(
            {t: {"text": changed.get(t, text), "facts": [f]} for t, (f, text) in first.items()}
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
    assert [p["topic"] for p in brief["points"]] == list(TOPICS)
    assert sent == []


def test_ai_reads_the_whole_picture_without_names_and_is_asked_once(ai, session):
    hr, sent = ai("Meera Nair", _write())
    brief = _brief(hr)
    assert (brief["source"], brief["degraded"]) == ("groq", False)
    assert [p["topic"] for p in brief["points"]] == list(TOPICS)
    assert [c["text"] for c in brief["citations"]] == [p["text"] for p in brief["points"]]
    people = [*session.scalars(select(User.full_name))]
    for private in [part for name in people for part in name.split()] + ["@", "/5"]:
        assert not re.search(rf"\b{re.escape(private)}\b", _prompt(sent[0]))
    # Nothing has changed, so the same brief is used again, on the page too.
    assert _brief(hr) == brief == hr.data("/hr/today")["brief"]
    assert len(sent) == 1


def test_the_whole_picture_matches_the_other_pages(ai):
    hr, sent = ai("Meera Nair", _write())
    _brief(hr)
    overview, figures = hr.data("/hr/overview"), hr.data("/hr/today")["figures"]
    worst = min(
        (d for d in overview["departments"] if d["overdue"]),
        key=lambda d: (-d["overdue"] / d["joiners"], d["name"]),
    )
    where = " ".join(_facts(sent[0], "where").values())
    assert where.startswith(f"The {worst['name']} department has")
    assert f"{worst['overdue']} of the {figures['late_steps']} late steps" in where
    training = " ".join(_facts(sent[0], "training").values())
    assert f"{figures['training_late']} of {figures['joiners']} joiners" in training


def test_new_facts_get_a_new_brief(ai, session, settings):
    hr, sent = ai("Meera Nair", _write())
    _brief(hr)
    before = hr.data("/hr/today")["version"]
    task = next(t for t in _assignment(session, "Kabir Malhotra").tasks if not t.completed_at)
    task.due_date = settings.today() - timedelta(days=40)
    session.commit()
    after = hr.data("/hr/today")
    assert after["version"] != before and after["brief"]["source"] == "fallback"
    _brief(hr)
    assert len(sent) == 2


@pytest.mark.parametrize(
    "changed",
    [
        {"cause": "J9 is stuck."},
        {"cause": "There are 777 late steps."},
        {"cause": "There are seventy or seven late steps."},
        {"cause": "A joiner is late and she needs help."},
        {"training": "The training waits on IT support."},
        {"cause": "See https://invented.example"},
        {"outlook": "Everything will be done within the week."},
        {"cause": "Late steps are waiting. " * 30},
        {"cause": "Late steps by age: 1, 2, 3, 4 and 5 days."},
        {"cause": " "},
        {"cause": "The Technology department holds everything up."},
    ],
    ids=[
        "person",
        "number",
        "number word",
        "pronoun",
        "wrong owner",
        "link",
        "deadline",
        "too long",
        "a list of numbers",
        "empty",
        "wrong department",
    ],
)
def test_a_sentence_that_strays_from_the_facts_is_replaced(ai, changed):
    hr, _ = ai("Meera Nair", _write(**changed))
    plain = hr.data("/hr/today")["brief"]["points"]
    brief = _brief(hr)
    assert (brief["source"], brief["points"]) == ("groq", plain)
    assert len(brief["citations"]) == len(TOPICS)


def test_an_answer_that_is_mostly_wrong_is_not_kept(ai):
    hr, _ = ai("Meera Nair", _write(**dict.fromkeys(TOPICS[:3], "J9 has 777 late steps.")))
    assert _brief(hr)["source"] == "fallback"


def test_a_sentence_only_uses_facts_from_its_own_topic(ai):
    def mixed(request):
        draft = json.loads(_write()(request).json()["choices"][0]["message"]["content"])
        draft["where"], draft["outlook"] = draft["outlook"], draft["where"]
        return _groq(draft)

    hr, _ = ai("Meera Nair", mixed)
    plain = hr.data("/hr/today")["brief"]["points"]
    assert _brief(hr)["points"] == plain


def test_two_facts_may_not_blend_into_a_false_one(ai):
    """ "Late" and "due in the next 7 days" are both true, but not of the same training."""

    def blended(request):
        draft = json.loads(_write()(request).json()["choices"][0]["message"]["content"])
        facts = _facts(request, "training")
        assert [text for text in facts.values() if "in the next 7 days" in text]
        draft["training"] = {
            "text": "1 joiner is late on mandatory training in the next 7 days.",
            "facts": list(facts),
        }
        return _groq(draft)

    hr, _ = ai("Meera Nair", blended)
    plain = hr.data("/hr/today")["brief"]["points"]
    assert _brief(hr)["points"] == plain


def test_the_main_fact_of_a_topic_may_not_be_left_out(ai):
    def skips(request):
        draft = json.loads(_write()(request).json()["choices"][0]["message"]["content"])
        label, text = list(_facts(request, "training").items())[-1]
        draft["training"] = {"text": text, "facts": [label]}
        return _groq(draft)

    hr, _ = ai("Meera Nair", skips)
    plain = hr.data("/hr/today")["brief"]["points"]
    assert _brief(hr)["points"] == plain


def test_nothing_late_is_said_plainly(ai, session):
    for joiner in session.scalars(select(OnboardingAssignment)):
        for task in joiner.tasks:
            task.status, task.completed_at = TaskStatus.COMPLETED, datetime.now(UTC)
    session.commit()
    hr, _ = ai("Meera Nair", _write())
    texts = [p["text"] for p in hr.data("/hr/today")["brief"]["points"]]
    assert texts[:3] == [
        "No department has late steps.",
        "Nothing is holding up onboarding, because no step is late.",
        "Nobody is late on mandatory training.",
    ]
    assert _brief(hr)["source"] == "groq"


@pytest.mark.parametrize("status", [429, 500, 401])
def test_the_brief_still_works_when_ai_is_down(ai, status):
    hr, sent = ai("Meera Nair", lambda r: httpx.Response(status, json={}))
    brief = _brief(hr)
    assert (brief["source"], brief["degraded"]) == ("fallback", True)
    assert len(brief["points"]) == len(TOPICS)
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
    facts = _prompt(sent[0]).lower()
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


def test_a_sent_message_without_a_result_comes_back(hr, session):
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


def test_an_alert_the_manager_ignored_is_raised(hr, session):
    hr.data("/hr/today")
    joiner = _assignment(session, "Sneha Iyer")
    alert = session.scalar(select(RiskAlert).where(RiskAlert.assignment_id == joiner.id))
    alert.status, alert.created_at = AlertStatus.OPEN, datetime.now(UTC) - timedelta(days=5)
    session.commit()
    (need,) = [n for n in hr.data("/hr/today")["needs"] if n["kind"] == "reminder"]
    assert need["title"] == "Remind Ananya Sharma about an alert"
    assert need["detail"] == "No response for 5 days."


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
    hr, sent = ai("Meera Nair", _write())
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
    assert brief["source"] == "groq"
    assert " of 40 joiners" in _prompt(sent[0])
    assert "Priya" not in sent[0].content.decode()
