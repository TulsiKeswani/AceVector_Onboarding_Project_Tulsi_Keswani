import json
import re

import httpx
import pytest


def _groq(content) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(content)}}]})


def _answer(**changes):
    draft = {
        "can_answer": True,
        "answer": "Most late work waits on IT support (F2). J1 needs help from M1 first.",
        "evidence": ["F2", "J1"],
    }
    return draft | changes


def _ask(person, question="Where are the onboarding bottlenecks?"):
    response = person.post("/api/hr/ask", json={"question": question})
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_only_hr_can_ask(browser):
    for name in ("Ananya Sharma", "Sneha Iyer"):
        person = browser(name)
        assert person.post("/api/hr/ask", json={"question": "Who?"}).status_code == 403
        assert person.post("/api/hr/summary").status_code == 403


def test_answers_use_real_names_and_cite_their_sources(ai):
    hr, _ = ai("Meera Nair", lambda r: _groq(_answer()))
    answer = _ask(hr)
    assert "Sneha Iyer needs help from Ananya Sharma" in answer["answer"]
    assert "F2" not in answer["answer"]
    assert (answer["source"], answer["degraded"]) == ("groq", False)
    assert answer["requires_human_approval"] is True
    fact, joiner = answer["citations"]
    assert "Sneha Iyer" in fact["text"]
    assert not re.search(r"\bJ\d", fact["text"])
    assert "waiting on" in fact["text"] and fact["assignment_id"] is None
    assert joiner["text"] == "Sneha Iyer" and joiner["assignment_id"]


def test_a_correct_owner_is_accepted(ai):
    text = "J1 has five late steps: 3 late steps wait on J1, one late step waits on IT support."
    hr, _ = ai("Meera Nair", lambda r: _groq(_answer(answer=text)))
    assert _ask(hr)["source"] == "groq"


def test_names_and_private_answers_are_never_sent_to_the_ai(ai):
    hr, sent = ai("Meera Nair", lambda r: _groq(_answer()))
    _ask(hr, "Is Sneha Iyer blocked by Ananya or Divya Rao?")
    text = sent[0].content.decode()
    for private in ("Sneha", "Iyer", "Ananya", "Divya", "@", "2/5", "still waiting for", "pulse"):
        assert private not in text


@pytest.mark.parametrize(
    "draft",
    [
        _answer(evidence=["F99"]),
        _answer(evidence=[]),
        _answer(answer="J9 is stuck."),
        _answer(answer="M9 is late."),
        _answer(answer="There are 777 late steps."),
        _answer(answer="See https://invented.example"),
        _answer(answer="J1 is late and she needs help."),
        _answer(answer="J1 is waiting on IT support and on a manager."),
        _answer(answer="J1 has two late steps waiting on their buddy."),
    ],
    ids=["source", "no source", "joiner", "manager", "number", "link", "pronoun", "owner", "count"],
)
def test_ungrounded_answers_are_replaced_by_rules(ai, draft):
    hr, _ = ai("Meera Nair", lambda r: _groq(draft))
    answer = _ask(hr)
    assert (answer["source"], answer["degraded"]) == ("fallback", True)
    assert "5 joiners are being onboarded" in answer["answer"]
    assert "waiting on" in answer["answer"]


def test_rules_can_answer_about_one_person(ai):
    hr, sent = ai("Meera Nair", None)
    answer = _ask(hr, "How is Priya doing?")
    assert answer["answer"].startswith("Priya Nair: Product Engineer in Technology")
    assert "manager Neha Kapoor" in answer["answer"]
    assert "1 waiting on their buddy: Meet Your Buddy" in answer["answer"]
    assert sent == []


def test_rules_choose_the_actions_and_ai_writes_the_summary(ai):
    hr, _ = ai("Meera Nair", lambda r: _groq(_answer()))
    data = hr.post("/api/hr/summary").json()["data"]
    assert data["source"] == "groq" and data["generated_at"]
    assert any("IT support" in a for a in data["actions"])
    assert any("mandatory training: Sneha Iyer" in a for a in data["actions"])


@pytest.mark.parametrize("status", [429, 500, 401])
def test_summary_still_works_when_ai_is_down(ai, status):
    hr, _ = ai("Meera Nair", lambda r: httpx.Response(status, json={}))
    data = hr.post("/api/hr/summary").json()["data"]
    assert (data["source"], data["degraded"]) == ("fallback", True)
    assert data["answer"] and data["actions"] and data["citations"]
