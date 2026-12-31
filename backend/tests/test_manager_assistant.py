import json

import httpx
import pytest
from sqlalchemy import select

from app.models import SupportIntervention

ASK = "/api/manager/ask"


def _groq(content) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(content)}}]})


def _answer(**changes):
    draft = {
        "can_answer": True,
        "answer": "J1 needs help first. POSH & PII Training and People Operations Training are "
        "late. Business Orientation waits on the HR team. Workspace & Systems Setup is waiting "
        "on IT support. Meet Your Buddy & Team Lunch waits on their buddy.",
        "evidence": ["J1"],
    }
    return draft | changes


def _draft(**changes):
    draft = {
        "message": "Your Workspace & Systems Setup is late, so I am raising it with IT for you.",
        "reason": "Work is blocked by IT (S1).",
        "evidence": ["S1"],
    }
    return draft | changes


def _ask(person, question="Who needs attention?"):
    response = person.post(ASK, json={"question": question})
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _suggest(person, name="Sneha Iyer"):
    joiners = person.data("/manager/joiners")
    joiner = next(j["assignment_id"] for j in joiners if j["full_name"] == name)
    response = person.post(f"/api/manager/joiners/{joiner}/suggest-support")
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_answer_names_the_right_people(ai):
    manager, _ = ai("Ananya Sharma", lambda r: _groq(_answer()))
    answer = _ask(manager)
    assert answer["answer"].startswith("Sneha Iyer needs help first.")
    assert [c["name"] for c in answer["citations"]] == ["Sneha Iyer"]
    assert (answer["source"], answer["degraded"]) == ("groq", False)
    assert answer["requires_human_approval"] is True


def test_no_names_or_survey_comments_leave_the_platform(ai):
    manager, sent = ai("Ananya Sharma", lambda r: _groq(_answer()))
    _ask(manager, "Is sneha or Rohan Gupta behind? Ask divya at divya.rao@example.com")
    ai_manager, drafts = ai("Ananya Sharma", lambda r: _groq(_draft()))
    _suggest(ai_manager)
    text = " ".join(r.content.decode().lower() for r in [*sent, *drafts])
    for private in ("sneha", "iyer", "rohan", "gupta", "divya", "@example", "training is on hold"):
        assert private not in text, private
    # Other managers' joiners are never included.
    assert "software engineer" not in text


@pytest.mark.parametrize(
    "draft",
    [
        _answer(evidence=["J9"]),
        _answer(evidence=[]),
        _answer(answer="J7 needs help."),
        _answer(answer="J1 is 99% complete."),
        _answer(answer="See https://invented.example"),
        _answer(answer="J1 is waiting on its buddy."),
    ],
    ids=[
        "unknown source",
        "no source",
        "unknown person",
        "made-up number",
        "link",
        "called a thing",
    ],
)
def test_ungrounded_answers_are_replaced_by_rules(ai, draft):
    manager, _ = ai("Ananya Sharma", lambda r: _groq(draft))
    # No rule answers this question, so only the checks on the AI answer can stop it.
    answer = _ask(manager, "Is there anything else to know?")
    assert (answer["source"], answer["degraded"]) == ("fallback", True)
    assert "Sneha Iyer" in answer["answer"] and "Mandatory training" in answer["answer"]


@pytest.mark.parametrize(
    ("name", "question", "expected"),
    [
        ("Ananya Sharma", "How is Rohan doing?", "Rohan Gupta is on track"),
        ("Vikram Singh", "Who needs attention?", "Everyone is on track"),
        ("Tara Bose", "Who needs attention?", "do not have any new joiners"),
    ],
)
def test_answers_without_any_ai_key(ai, name, question, expected):
    manager, sent = ai(name, None)
    assert expected in _ask(manager, question)["answer"]
    assert sent == []


def test_support_is_drafted_but_never_sent(ai, session):
    manager, _ = ai("Ananya Sharma", lambda r: _groq(_draft()))
    draft = _suggest(manager)
    assert (draft["type"], draft["reason"]) == ("escalation", "Work is blocked by IT.")
    (evidence,) = draft["evidence"]
    assert evidence["detail"] == "Mandatory training is overdue"
    assert evidence["tasks"] == ["POSH & PII Training"] and len(evidence["task_ids"]) == 1
    assert draft["generated_at"]
    assert draft["requires_human_approval"] is True
    assert session.scalars(select(SupportIntervention)).all() == []


@pytest.mark.parametrize(
    "draft",
    [
        _draft(message="You are at risk, so let's talk."),
        _draft(message="You gave a low rating."),
        _draft(message="Meet me at 10:30."),
        _draft(evidence=["S9"]),
        _draft(type="resource"),  # Rules choose the type, never the model.
    ],
    ids=["risk label", "survey rating", "made-up time", "unknown reason", "chose the type"],
)
def test_unsuitable_drafts_are_replaced_by_rules(ai, draft):
    manager, _ = ai("Ananya Sharma", lambda r: _groq(draft))
    suggestion = _suggest(manager)
    assert suggestion["degraded"] is True
    assert suggestion["type"] == "escalation"
    assert "IT support" in suggestion["message"]


def test_only_the_joiners_manager_gets_help(ai, assignment):
    path = f"/api/manager/joiners/{assignment('Sneha Iyer').id}/suggest-support"
    for name in ("Rahul Verma", "Meera Nair", "Sneha Iyer"):
        person, sent = ai(name, lambda r: _groq(_draft()))
        assert person.post(path).status_code == 403
        assert sent == []
    assert ai("Meera Nair", None)[0].post(ASK, json={"question": "Who?"}).status_code == 403


def test_later_steps_are_not_described_as_waiting_on_the_manager(ai):
    manager, sent = ai("Neha Kapoor", lambda r: _groq(_answer()))
    _ask(manager)
    assert "Skip-Level" not in sent[0].content.decode()  # Months away.


@pytest.mark.parametrize(
    ("manager", "name", "kind", "text"),
    [
        ("Ananya Sharma", "Sneha Iyer", "escalation", "waiting on IT support for Workspace"),
        ("Neha Kapoor", "Priya Nair", "one_on_one", "waiting on me for"),
        ("Ananya Sharma", "Rohan Gupta", "one_on_one", "how things are going"),
    ],
)
def test_rules_choose_the_support(ai, manager, name, kind, text):
    suggestion = _suggest(ai(manager, None)[0], name)
    assert suggestion["type"] == kind
    assert text in suggestion["message"]


def test_advice_is_always_something_to_do(ai):
    late_steps_only = _answer(answer="J1 is delayed. POSH & PII Training waits on the HR team.")
    for reply in (None, lambda r: _groq(late_steps_only)):
        manager, _ = ai("Ananya Sharma", reply)
        for question in (
            "How can I support Sneha?",
            "What actions do you suggest for Sneha?",
            "What should I do to help Sneha Iyer?",
        ):
            answer = _ask(manager, question)
            assert answer["source"] == "fallback"
            for action in (
                "What you can do: Remind HR about Business Orientation",
                "Talk with them about POSH & PII Training and People Operations Training",
                "Remind HR that Workspace & Systems Setup is waiting on IT support",
            ):
                assert action in answer["answer"], question


def test_a_good_ai_answer_with_every_action_is_kept(ai):
    draft = _answer(
        answer="J1 is delayed. Remind HR about Business Orientation, and that Workspace & Systems "
        "Setup is waiting on IT support. Talk with them about POSH & PII Training and People "
        "Operations Training. Remind their buddy about Meet Your Buddy & Team Lunch."
    )
    answer = _ask(ai("Ananya Sharma", lambda r: _groq(draft))[0], "How can I support Sneha?")
    assert answer["source"] == "groq"


def test_advice_for_someone_who_is_fine(ai):
    answer = _ask(ai("Ananya Sharma", None)[0], "How can I help Rohan?")
    assert "Rohan Gupta is on track, and nothing needs you right now." in answer["answer"]
