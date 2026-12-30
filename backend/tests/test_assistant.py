import json
import uuid

import httpx
import pytest
from sqlalchemy import delete, select

from app.models import Feedback, TaskExplanation, TaskInstance, TemplateTask
from app.services.guides import sync_guides, written_guide
from app.services.tasks import TaskAction, perform


def _groq(content) -> httpx.Response:
    text = content if isinstance(content, str) else json.dumps(content)
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


def _gemini(content) -> httpx.Response:
    step = {"type": "model_output", "content": [{"type": "text", "text": json.dumps(content)}]}
    return httpx.Response(200, json={"steps": [{"type": "thought"}, step]})


def _is_groq(request) -> bool:
    return "groq" in request.url.host


def _draft(**changes):
    draft = {
        "can_answer": True,
        "answer": "Finish your POSH & PII Training first (T13), then People Operations Training.",
        "evidence": ["T13"],
        "suggested_tasks": ["T13"],
        "confidence": "high",
    }
    return draft | changes


def _ask(person, question="What should I complete this week?"):
    response = person.post("/api/assistant/ask", json={"question": question})
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_answer_with_sources(ai):
    person, sent = ai("Sneha Iyer", lambda r: _groq(_draft()))
    answer = _ask(person)
    assert answer["answer"] == (
        "Finish your POSH & PII Training first, then People Operations Training."
    )
    assert [c["title"] for c in answer["citations"]] == ["POSH & PII Training"]
    assert (answer["source"], answer["degraded"]) == ("groq", False)
    assert answer["requires_human_approval"] is True
    assert len(sent) == 1


def test_no_personal_details_leave_the_platform(ai):
    person, sent = ai("Sneha Iyer", lambda r: _groq(_draft()))
    _ask(person, "Can ananya sharma or Divya help Sneha? Mail me at sneha.iyer@example.com")
    body = sent[0].content.decode().lower()
    for private in ("ananya", "sharma", "divya", "sneha", "iyer", "@example.com", "system access,"):
        assert private not in body
    assert "the manager" in body


def test_gemini_takes_over_and_does_not_store(ai):
    def handler(request):
        return httpx.Response(429) if _is_groq(request) else _gemini(_draft())

    person, sent = ai("Sneha Iyer", handler)
    assert _ask(person)["source"] == "gemini"
    assert [_is_groq(r) for r in sent] == [True, False]
    assert json.loads(sent[1].content)["store"] is False


def _timeout(request):
    raise httpx.ReadTimeout("slow", request=request)


@pytest.mark.parametrize(
    ("handler", "calls"),
    [
        (lambda r: httpx.Response(429), 2),
        (lambda r: httpx.Response(401), 2),
        (lambda r: httpx.Response(503), 4),
        (_timeout, 2),
        (lambda r: httpx.Response(200, text="not json"), 2),
        (lambda r: httpx.Response(200, json={"unexpected": []}), 2),
        (lambda r: _groq("{broken"), 2),
        (lambda r: _groq(_draft(evidence=["T99"])), 2),
        (lambda r: _groq(_draft(evidence=[])), 2),
        (lambda r: _groq(_draft(suggested_tasks=["T9"])), 2),
        (lambda r: _groq(_draft(answer="See https://invented.example")), 2),
    ],
    ids=[
        "rate limited",
        "bad key",
        "outage",
        "timeout",
        "not json",
        "wrong envelope",
        "broken json",
        "invented source",
        "no source",
        "someone else's task",
        "invented link",
    ],
)
def test_every_ai_failure_still_gives_an_answer(ai, handler, calls):
    person, sent = ai("Sneha Iyer", handler)
    answer = _ask(person)
    assert (answer["source"], answer["degraded"]) == ("fallback", True)
    assert answer["citations"][0]["title"] == "POSH & PII Training"
    assert len(sent) == calls


def test_question_outside_the_material(ai):
    draft = _draft(can_answer=False, answer="", evidence=[], suggested_tasks=[], confidence="low")
    person, _ = ai("Sneha Iyer", lambda r: _groq(draft))
    answer = _ask(person, "Who won the match?")
    assert "could not find" in answer["answer"]
    assert answer["citations"] == []


@pytest.mark.parametrize(
    ("name", "question", "expected"),
    [
        ("Sneha Iyer", "What should I complete this week?", "POSH & PII Training"),
        ("Rohan Gupta", "What should I complete this week?", "Nothing is due from you"),
        ("Aarav Mehta", "Who do I contact about a laptop problem?", "contact HR for policy"),
        ("Aarav Mehta", "What is POSH?", "Prevention of Sexual Harassment"),
        ("Rohan Gupta", "Who won the cricket match?", "could not find that"),
    ],
)
def test_answers_without_any_ai_key(ai, name, question, expected):
    person, sent = ai(name, None)
    answer = _ask(person, question)
    assert expected in answer["answer"]
    assert answer["degraded"] is True
    assert sent == []


def test_only_joiners_can_ask(ai):
    person, sent = ai("Rahul Verma", lambda r: _groq(_draft()))
    response = person.post("/api/assistant/ask", json={"question": "Who needs attention?"})
    assert response.status_code == 404
    assert sent == []


def _posh(person):
    tasks = person.data("/me/journey")["tasks"]
    return next(t["id"] for t in tasks if t["title"].startswith("POSH"))


GUIDE = {
    "about": "You write down how the team works.",
    "steps": [
        {"do": "Read the page", "how": "Look for the names of the stages."},
        {"do": "Write one line on each", "how": "Use your own words."},
    ],
    "words": [{"word": "Stage", "meaning": "One part of the work."}],
    "example_title": "A line you can copy",
    "example_text": "Stage: [name]",
    "done": "You have one line for each stage.",
}


def _own_step(person, session, **changes) -> str:
    """A step someone made up, so there is no company guide to it."""
    task = _posh(person)
    definition = session.get(TaskInstance, uuid.UUID(task)).definition
    for name, value in ({"title": "Map our stages", "resource_id": None} | changes).items():
        setattr(definition, name, value)
    session.execute(delete(TaskExplanation))
    session.flush()
    session.expire_all()
    return f"/api/assistant/tasks/{task}/explain"


def test_every_catalog_step_has_a_guide_and_needs_no_ai(ai, session):
    person, sent = ai("Sneha Iyer", None)
    session.execute(delete(TaskExplanation))
    for task in person.get("/api/me/journey").json()["data"]["tasks"]:
        guide = person.post(f"/api/assistant/tasks/{task['id']}/explain").json()["data"]
        assert guide["source"] == "company" and not guide["degraded"]
        assert len(guide["steps"]) >= 2 and all(s["do"] and s["how"] for s in guide["steps"])
    assert sent == []
    current = session.scalars(select(TemplateTask).where(TemplateTask.retired_at.is_(None))).all()
    assert [t.title for t in current if not t.steps and written_guide(t) is None] == []


def test_a_guide_is_not_used_for_a_step_that_was_rewritten(session):
    step = session.scalars(select(TemplateTask).where(TemplateTask.key == "posh_pii_training"))
    step = step.first()
    assert written_guide(step) is not None
    step.steps = ["Part one"]
    assert written_guide(step) is None
    step.steps, step.summary = [], "Something else entirely"
    assert written_guide(step) is None


def test_saved_company_guides_follow_the_file(session):
    saved = session.scalars(select(TaskExplanation)).first()
    right, saved.guide = saved.guide, {**saved.guide, "about": "Old text"}
    session.flush()
    sync_guides(session)
    assert saved.guide == right


def test_a_guide_from_ai_is_saved_and_reused(ai, session):
    person, sent = ai("Sneha Iyer", lambda r: _groq(GUIDE))
    path = _own_step(person, session)
    first, second = person.post(path).json()["data"], person.post(path).json()["data"]
    assert first == second == GUIDE | {"source": "groq", "degraded": False}
    assert len(sent) == 1
    assert session.scalars(select(TaskExplanation)).one().guide == GUIDE


def test_a_guide_by_rules_is_complete_and_not_saved(ai, session):
    person, _ = ai("Sneha Iyer", lambda r: httpx.Response(503))
    path = _own_step(person, session, steps=["Find the page", "Write it down"])
    data = person.post(path).json()["data"]
    assert (data["source"], data["degraded"]) == ("fallback", True)
    does = [step["do"] for step in data["steps"]]
    assert does[-3:] == ["Find the page", "Write it down", "Send it for review"]
    assert session.scalars(select(TaskExplanation)).all() == []


def test_cannot_explain_someone_elses_task(ai, browser):
    task = _posh(browser("Sneha Iyer"))
    for name in ("Priya Nair", "Divya Rao"):
        person, _ = ai(name, None)
        assert person.post(f"/api/assistant/tasks/{task}/explain").status_code == 403


def test_assistant_use_is_limited(ai):
    person, _ = ai("Kabir Malhotra", None)
    codes = [
        person.post("/api/assistant/ask", json={"question": "What next?"}).status_code
        for _ in range(31)
    ]
    assert codes == [200] * 30 + [429]


def test_groq_gets_a_second_try_when_it_ignores_the_format(ai):
    refusal = httpx.Response(400, json={"error": {"code": "json_validate_failed"}})
    replies = iter([refusal, _groq(_draft())])
    person, sent = ai("Sneha Iyer", lambda r: next(replies))
    assert _ask(person)["source"] == "groq"
    assert len(sent) == 2


@pytest.mark.parametrize(
    "bad",
    [
        {"about": "Watch the training video, then pass the quiz."},
        {"example_text": "Write to help@example.com"},
        {"done": "See https://example.com"},
        {"about": "Open the “Marketplace Sales Template” first."},
        {"example_text": "Look at the table sales_2024_q1.xlsx"},
        {"steps": GUIDE["steps"][:1]},
        {"about": " "},
        {"example_title": ""},
    ],
)
def test_a_guide_with_invented_or_missing_parts_is_not_shown(ai, session, bad):
    person, sent = ai("Sneha Iyer", lambda r: _groq(GUIDE | bad))
    path = _own_step(person, session)
    assert person.post(path).json()["data"]["source"] == "fallback"
    assert len(sent) == 2
    assert session.scalars(select(TaskExplanation)).all() == []


def test_a_source_written_out_in_full_still_counts(ai):
    draft = _draft(evidence=["T13: POSH & PII Training. Learn how we keep the workplace safe."])
    person, sent = ai("Sneha Iyer", lambda r: _groq(draft))
    answer = _ask(person)
    assert (answer["source"], len(sent)) == ("groq", 1)
    assert [c["title"] for c in answer["citations"]] == ["POSH & PII Training"]


def test_the_model_may_only_choose_known_sources(ai):
    person, sent = ai("Sneha Iyer", lambda r: _groq(_draft()))
    _ask(person)
    body = json.loads(sent[0].content)
    fields = body["response_format"]["json_schema"]["schema"]["properties"]
    assert "T13" in fields["evidence"]["items"]["enum"]
    assert "T9" not in fields["suggested_tasks"]["items"]["enum"]


SECRET_WORDS = "Add the numbers for Meera's team."


@pytest.fixture
def sent_back(session, actor, task):
    """Aarav's manager looked at his shadowing notes and asked for changes."""
    step = task("Aarav Mehta", "role_shadowing")
    perform(session, actor("Rahul Verma"), step.id, TaskAction.REQUEST_CHANGES, text=SECRET_WORDS)
    session.commit()
    return step.definition.title


@pytest.mark.parametrize(
    "question",
    [
        "What feedback did my manager give me?",
        "Did Rahul give me any feedback?",
        "What changes did my manager ask for?",
        "What did my manager say about my work?",
    ],
)
def test_feedback_is_told_in_full_without_ai(ai, sent_back, question):
    person, _ = ai("Aarav Mehta", None)
    answer = _ask(person, question)["answer"]
    assert SECRET_WORDS in answer and sent_back in answer
    assert "Rahul Verma gave feedback" in answer


def test_the_words_of_feedback_are_shown_but_never_sent(ai, sent_back):
    draft = _draft(answer="P1 told you: F1.", evidence=["F1"], suggested_tasks=[])
    person, sent = ai("Aarav Mehta", lambda r: _groq(draft))
    answer = _ask(person, "What feedback did my manager give me?")
    assert answer["source"] == "groq"
    assert answer["answer"] == f"Rahul Verma told you: “{SECRET_WORDS}”."
    assert SECRET_WORDS not in sent[0].content.decode()


def test_ai_cannot_say_there_is_no_feedback_when_there_is(ai, sent_back):
    draft = _draft(answer="Your manager has not given feedback yet.", suggested_tasks=[])
    person, _ = ai("Aarav Mehta", lambda r: _groq(draft))
    answer = _ask(person, "What feedback did my manager give me?")
    assert answer["source"] == "fallback" and SECRET_WORDS in answer["answer"]


def test_feedback_that_was_not_shared_stays_hidden(ai, session, assignment):
    a = assignment("Sneha Iyer")
    session.execute(delete(Feedback).where(Feedback.assignment_id == a.id))
    session.add(Feedback(assignment_id=a.id, author_id=a.manager_id, body="PRIVATE"))
    session.commit()
    person, _ = ai("Sneha Iyer", None)
    answer = _ask(person, "What feedback did I get?")["answer"]
    assert answer == "No feedback has been shared with you yet."


def test_feedback_on_one_step_only(ai, sent_back):
    person, _ = ai("Aarav Mehta", None)
    answer = _ask(person, "Is there feedback on POSH & PII Training?")["answer"]
    assert answer == "No feedback has been shared with you on POSH & PII Training yet."
    assert SECRET_WORDS in _ask(person, f"What feedback is there on {sent_back}?")["answer"]


def test_giving_feedback_is_another_question(ai, sent_back):
    person, _ = ai("Aarav Mehta", None)
    assert SECRET_WORDS not in _ask(person, "How do I give feedback to my manager?")["answer"]


@pytest.mark.parametrize("question", ["What should I do next?", "What should I do this week?"])
def test_work_that_was_sent_back_comes_with_what_to_do(ai, sent_back, question):
    person, _ = ai("Aarav Mehta", None)
    answer = _ask(person, question)
    assert f"Changes were asked for on {sent_back}, due" in answer["answer"]
    assert "Read the feedback, then send it again." in answer["answer"]
    assert sent_back in [t["title"] for t in answer["suggested_tasks"]]


def test_work_that_is_not_due_this_week_is_not_called_due(ai, session, actor, task):
    step = task("Sneha Iyer", "business_overview")
    perform(session, actor("Sneha Iyer"), step.id, TaskAction.START)
    session.commit()
    title, day = step.definition.title, f"{step.due_date.day} {step.due_date:%B}"
    person, _ = ai("Sneha Iyer", None)
    text = _ask(person)["answer"]
    assert f"You have started {title}, due {day}." in text
    assert title not in text.split("You have started")[0]


def test_ai_cannot_add_a_later_task_to_this_week(ai, task):
    later = task("Sneha Iyer", "business_overview").definition.title
    text = f"This week, do POSH & PII Training, People Operations Training and {later}."
    person, _ = ai("Sneha Iyer", lambda r: _groq(_draft(answer=text)))
    answer = _ask(person)
    assert answer["source"] == "fallback" and later not in answer["answer"]
