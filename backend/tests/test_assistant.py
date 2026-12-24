import json
from collections.abc import Callable

import httpx
import pytest
from sqlalchemy import select

from app.ai import client as ai_client
from app.api.assistant import get_providers
from app.models import TaskExplanation


@pytest.fixture
def ai(browser, settings, monkeypatch):
    """Replaces the AI services. Each handler gets the request and returns a response."""
    monkeypatch.setattr(ai_client, "RETRY_DELAY_SECONDS", 0)
    sent: list[httpx.Request] = []

    def connect(name: str, handler: Callable[[httpx.Request], httpx.Response] | None):
        def record(request: httpx.Request) -> httpx.Response:
            sent.append(request)
            return handler(request)

        person = browser(name)
        keys = {
            "groq_api_key": "groq-test",
            "groq_model": "groq-model",
            "groq_base_url": "https://groq.example.com",
            "gemini_api_key": "gemini-test",
            "gemini_model": "gemini-model",
            "gemini_base_url": "https://gemini.example.com",
        }
        if handler is None:
            keys = dict.fromkeys(keys, "")
        config = type(settings)(**(settings.model_dump() | keys))
        http = httpx.Client(transport=httpx.MockTransport(record))
        person.app.dependency_overrides[get_providers] = lambda: ai_client.configured_providers(
            config, http
        )
        return person, sent

    return connect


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
        "answer": "Finish your POSH training first (T12).",
        "evidence": ["T12"],
        "suggested_tasks": ["T12"],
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
    assert answer["answer"] == "Finish your POSH training first."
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


def test_explanation_is_generated_once(ai, session):
    steps = ["Open the guide.", "Finish the training.", "Send it for review."]
    person, sent = ai("Sneha Iyer", lambda r: _groq({"steps": steps}))
    path = f"/api/assistant/tasks/{_posh(person)}/explain"
    first, second = person.post(path).json()["data"], person.post(path).json()["data"]
    assert first == second == {"steps": steps, "source": "groq", "degraded": False}
    assert len(sent) == 1
    assert session.scalars(select(TaskExplanation)).one().steps == steps


def test_explanation_fallback_is_not_saved(ai, session):
    person, _ = ai("Sneha Iyer", lambda r: httpx.Response(503))
    data = person.post(f"/api/assistant/tasks/{_posh(person)}/explain").json()["data"]
    assert data["degraded"] is True and len(data["steps"]) == 3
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


def test_invented_activities_are_not_shown(ai, session):
    invented = ["Read the guide.", "Watch the training video.", "Pass the quiz."]
    person, sent = ai("Sneha Iyer", lambda r: _groq({"steps": invented}))
    data = person.post(f"/api/assistant/tasks/{_posh(person)}/explain").json()["data"]
    assert data["degraded"] is True
    assert "video" not in " ".join(data["steps"]).lower()
    assert len(sent) == 2
    assert session.scalars(select(TaskExplanation)).all() == []
