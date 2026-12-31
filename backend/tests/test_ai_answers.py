"""AI answers are correct and complete, or the next model answers, or rules do."""

import json
import re

import httpx
import pytest
from sqlalchemy import delete

from app import measure_ai
from app.ai.lookup import Found, dates_in, fits, is_whole, mention, right_owners
from app.models import TaskExplanation
from app.models.enums import TaskParty
from app.schemas.assistant import GuideStep, TaskGuide
from app.services.guides import save_guide

PATHS = {"joiner": "/api/assistant/ask", "manager": "/api/manager/ask", "hr": "/api/hr/ask"}
PEOPLE = {"joiner": "Sneha Iyer", "manager": "Ananya Sharma", "hr": "Meera Nair"}


def _reply(request, content) -> httpx.Response:
    text = json.dumps(content)
    if "groq" in request.url.host:
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})
    step = {"type": "model_output", "content": [{"type": "text", "text": text}]}
    return httpx.Response(200, json={"steps": [step]})


def _draft(role, answer, evidence=None, can_answer=True):
    draft = {"can_answer": can_answer, "answer": answer}
    draft["evidence"] = evidence or (["T13"] if role == "joiner" else ["J1"])
    if role == "joiner":
        draft |= {"suggested_tasks": [], "confidence": "high"}
    return draft


def _ask(ai, role, question, *answers):
    """Asks once. Groq gives the first answer and Gemini the second. None is an outage."""

    def handler(request):
        draft = answers[0 if "groq" in request.url.host else -1]
        return httpx.Response(429) if draft is None else _reply(request, draft)

    person, sent = ai(PEOPLE[role], handler if answers else None)
    response = person.post(PATHS[role], json={"question": question})
    assert response.status_code == 200, response.text
    return response.json()["data"], sent


# The order: the first model, the second model, then rules

COMPLETE = {
    "joiner": ("Who is my manager?", "Your manager is P1.", ["P1"], "Ananya Sharma"),
    "manager": ("How many joiners do I have?", "You have two joiners.", ["J1"], "two"),
    "hr": ("Who has no buddy?", "Every joiner has a buddy.", ["J1"], "Every joiner has"),
}


@pytest.mark.parametrize("role", PATHS)
def test_the_second_model_answers_when_the_first_is_down(ai, role):
    question, text, evidence, expected = COMPLETE[role]
    answer, sent = _ask(ai, role, question, None, _draft(role, text, evidence))
    assert (answer["source"], answer["degraded"]) == ("gemini", False)
    assert expected in answer["answer"] and len(sent) == 2


@pytest.mark.parametrize("role", PATHS)
def test_rules_answer_when_both_models_are_down(ai, role):
    question, _, _, _ = COMPLETE[role]
    answer, sent = _ask(ai, role, question, None, None)
    assert (answer["source"], answer["degraded"]) == ("fallback", True)
    expected = {"joiner": "Ananya Sharma", "manager": "2 joiners", "hr": "Every joiner has a buddy"}
    assert expected[role] in answer["answer"] and len(sent) == 2


@pytest.mark.parametrize("role", PATHS)
def test_the_second_model_answers_when_the_first_wrongly_gives_up(ai, role):
    question, text, evidence, _ = COMPLETE[role]
    gave_up = _draft(role, "", can_answer=False)
    answer, _ = _ask(ai, role, question, gave_up, _draft(role, text, evidence))
    assert answer["source"] == "gemini"


@pytest.mark.parametrize("role", PATHS)
def test_rules_answer_when_both_models_wrongly_give_up(ai, role):
    question, _, _, _ = COMPLETE[role]
    gave_up = _draft(role, "", can_answer=False)
    answer, sent = _ask(ai, role, question, gave_up, gave_up)
    assert (answer["source"], answer["degraded"], len(sent)) == ("fallback", True, 2)


@pytest.mark.parametrize("role", PATHS)
def test_the_second_model_is_asked_when_no_rule_fits(ai, role):
    question = "Who won the cricket match?"
    gave_up = _draft(role, "", can_answer=False)
    known = "Onboarding is going on." if role != "joiner" else "Your plan is open."
    answer, sent = _ask(ai, role, question, gave_up, _draft(role, known))
    assert (answer["source"], len(sent)) == ("gemini", 2)
    # Nobody knows, and the models are up, so the answer is not shown as an outage.
    answer, _ = _ask(ai, role, question, gave_up, gave_up)
    assert "could not find that" in answer["answer"] and not answer["degraded"]


@pytest.mark.parametrize(
    ("text", "whole"),
    [
        ("Ananya Sharma is listed as the owner and.", False),
        ("It is with the. Ask your buddy.", False),
        ("Ask the person you are waiting on.", True),
        ("Join Team A.", True),
    ],
)
def test_a_sentence_that_stops_in_the_middle_is_noticed(text, whole):
    assert is_whole(text) is whole


def test_an_answer_that_was_cut_off_is_not_shown(ai):
    def handler(request):
        if "groq" not in request.url.host:
            return httpx.Response(503)
        content = json.dumps(_draft("hr", "Every joiner has a buddy."))
        choice = {"finish_reason": "length", "message": {"content": content}}
        return httpx.Response(200, json={"choices": [choice]})

    hr, _ = ai("Meera Nair", handler)
    answer = hr.post("/api/hr/ask", json={"question": "Who has no buddy?"}).json()["data"]
    assert answer["source"] == "fallback"


# Wrong or incomplete answers that real models gave


@pytest.mark.parametrize(
    ("role", "question", "wrong"),
    [
        ("joiner", "What is waiting on my buddy?", "Your buddy is waiting on you for T10."),
        ("joiner", "Which tasks are overdue?", "The overdue task is POSH & PII Training."),
        ("joiner", "When is my POSH training due?", "POSH & PII Training is due on 3 May 2030."),
        ("joiner", "Tell me something", "Finish POSH & PII Training by 3 May 2030."),
        ("joiner", "Tell me something", "You have 45 tasks left."),
        ("joiner", "Tell me something", "POSH & PII Training is mandatory and"),
        ("joiner", "Tell me something", "POSH & PII Training has your manager as the owner and."),
        ("joiner", "Tell me something", "Workspace & Systems Setup is waiting on your buddy."),
        ("manager", "Who has no buddy?", "J1 has no buddy yet."),
        ("manager", "What is waiting on me?", "J2 is waiting on you."),
        ("manager", "Tell me something", "J1 is waiting on you for Workspace & Systems Setup."),
        ("manager", "Tell me something", "J1 has seven late tasks."),
        ("hr", "Tell me something", "Ask M1 about POSH & PII Training for J1."),
        ("hr", "What HR interventions do you recommend this week?", "Remind the managers."),
        ("hr", "Who has no buddy?", "J1, J2 and J3 have no buddy."),
        ("hr", "What is waiting on IT?", "Nothing is waiting on IT support."),
        ("hr", "Which mandatory training is late?", "POSH & PII Training is late."),
    ],
)
def test_a_wrong_or_incomplete_answer_is_never_shown(ai, role, question, wrong):
    draft = _draft(role, wrong)
    answer, sent = _ask(ai, role, question, draft, draft)
    assert answer["source"] == "fallback" and len(sent) == 2
    assert wrong[:25] not in answer["answer"]


# What rules answer from the records alone


@pytest.mark.parametrize(
    ("role", "question", "expected"),
    [
        ("joiner", "Who is my buddy?", ["Your buddy is Divya Rao."]),
        ("joiner", "When is my POSH training due?", ["was due on", "is overdue"]),
        (
            "joiner",
            "Which tasks are overdue?",
            [
                "Workspace & Systems Setup",
                "waiting on IT support",
                "Meet Your Buddy & Team Lunch",
                "waiting on your buddy",
                "POSH & PII Training",
            ],
        ),
        ("joiner", "What is waiting on IT?", ["Waiting on IT support: Workspace & Systems Setup"]),
        ("joiner", "What have I finished so far?", ["steps in your plan are finished", "Welcome"]),
        ("joiner", "How many days of paid leave do I get?", ["could not find that"]),
        ("joiner", "What is the dress code?", ["could not find that"]),
        ("manager", "Who needs my help first?", ["Sneha Iyer is delayed", "POSH & PII Training"]),
        ("manager", "What is waiting on me?", ["Waiting on you now: Sneha Iyer"]),
        ("manager", "How many joiners do I have?", ["2 joiners are being onboarded"]),
        ("manager", "Who has no buddy?", ["Every joiner has a buddy."]),
        ("manager", "Does Sneha have a buddy or not?", ["Sneha Iyer already has a buddy."]),
        ("manager", "Which mandatory training is late?", ["Sneha Iyer (POSH & PII Training)"]),
        ("manager", "What is Sneha's salary?", ["could not find an exact answer"]),
        ("hr", "Which department is falling behind?", ["is the furthest behind", "wait on"]),
        ("hr", "Which department is slowest and why?", ["is the furthest behind", "Reasons for"]),
        (
            "hr",
            "What HR interventions do you recommend this week?",
            ["finish what waits on the HR team: Business Orientation for Sneha", "Remind"],
        ),
        ("hr", "What should we do first?", ["finish what waits on the HR team"]),
        ("hr", "Who is waiting on IT?", ["Late and waiting on IT support: Sneha Iyer"]),
        ("hr", "Which managers have late steps?", ["Rahul Verma for Aarav Mehta"]),
        ("hr", "Which joiners are on track?", ["joiners are on track", "Rohan Gupta"]),
        ("hr", "How is the team of Neha Kapoor doing?", ["Joiners of Neha Kapoor: Priya Nair"]),
        ("hr", "Who joins next week?", ["Nobody joins in the next 7 days."]),
        ("hr", "How is onboarding going overall?", ["5 joiners are being onboarded"]),
        ("hr", "What was the average check-in?", ["check-ins average"]),
        ("hr", "What did Priya say in the survey?", ["is private"]),
    ],
)
def test_rules_answer_the_question_that_was_asked(ai, role, question, expected):
    answer, sent = _ask(ai, role, question)
    assert sent == []
    for part in expected:
        assert part in answer["answer"], answer["answer"]
    # No label, blank or half sentence reaches the reader.
    assert not re.search(r"\b[A-Z]\d{1,2}\b", answer["answer"])
    assert is_whole(answer["answer"])


def test_the_managers_name_is_shown_but_never_sent(ai):
    answer, sent = _ask(
        ai, "joiner", "Who is my manager?", _draft("joiner", "Your manager is P1.", ["P1"])
    )
    assert answer["answer"] == "Your manager is Ananya Sharma."
    assert "Ananya" not in sent[0].content.decode()


def test_a_joiner_without_a_buddy_is_told_who_chooses_one(ai, assignment, session):
    assignment("Sneha Iyer").buddy_id = None
    session.commit()
    answer, _ = _ask(ai, "joiner", "Who is my buddy?")
    assert answer["answer"] == (
        "You do not have a buddy yet. Ananya Sharma, your manager, chooses one."
    )
    answer, _ = _ask(ai, "hr", "Who has no buddy?")
    assert answer["answer"] == "No buddy has been chosen yet for: Sneha Iyer."


def test_a_label_in_the_text_becomes_the_title(ai):
    draft = _draft("joiner", "Start with T13, since T9 (Workspace & Systems Setup) is with IT.")
    answer, _ = _ask(ai, "joiner", "Tell me something", draft)
    assert answer["answer"] == (
        "Start with POSH & PII Training, since Workspace & Systems Setup is with IT."
    )


def test_tasks_to_open_are_offered_only_when_they_fit(ai):
    draft = _draft("joiner", "POSH stands for Prevention of Sexual Harassment.", ["R4"])
    answer, _ = _ask(ai, "joiner", "What is POSH?", draft | {"suggested_tasks": ["T13"]})
    assert (answer["source"], answer["suggested_tasks"]) == ("groq", [])


# The checks themselves


@pytest.mark.parametrize(
    "text",
    ["Plan & Goals (KRA) is late.", "Plan and Goals is late.", "Do plan & goals – now."],
)
def test_a_title_is_found_in_other_spellings(text):
    assert mention("Plan & Goals (KRA)").search(text)


def test_labels_are_not_confused():
    assert not mention("J1").search("J10 is late.")
    assert mention("2").search("Two joiners are late.")


def test_dates_match_in_any_order():
    assert dates_in("Due 23 December, or Dec 23rd.") == {(23, "dec")}


def test_who_a_step_waits_on_must_be_right():
    waits = {"Team Lunch": [TaskParty.BUDDY], "Meet Your Buddy": [TaskParty.IT]}
    assert right_owners("Team Lunch is waiting on your buddy.", waits, TaskParty.JOINER)
    assert not right_owners("Your buddy is waiting on you for Team Lunch.", waits, TaskParty.JOINER)
    # A title that holds the word "buddy" does not name the buddy.
    assert right_owners("They are waiting on IT for Meet Your Buddy.", waits, None)


def test_a_list_stays_a_list():
    found = Found("Finish A.\nRemind M1.", ("F1",), ("M1",))
    assert fits("Finish A.\nThen remind M1.", found)
    assert not fits("Finish A, then remind M1.", found)


def test_everything_fits_when_no_rule_answers():
    assert fits("Anything.", None)


# Messages that a person sends


def _hr_draft(ai, assignment, send_to, message):
    path = f"/api/hr/joiners/{assignment('Sneha Iyer').id}/escalation-draft?send_to={send_to}"
    draft = {"message": message, "evidence": ["F1"]}
    hr, _ = ai("Meera Nair", lambda request: _reply(request, draft))
    return hr.post(path).json()["data"]


def test_a_correct_message_is_used(ai, assignment):
    text = "J1 is waiting on you for Meet Your Buddy & Team Lunch. Please finish it this week."
    draft = _hr_draft(ai, assignment, "buddy", text)
    assert (draft["source"], draft["message"]) == ("groq", text.replace("J1", "Sneha Iyer"))


@pytest.mark.parametrize(
    "message",
    [
        "Meet Your Buddy & Team Lunch is late. Please finish it this week.",
        "J1 is waiting on you. Please finish what is late this week.",
        "J1 is waiting on you for Meet Your Buddy & Team Lunch. Please finish it by Friday.",
        "J1 is waiting on HR for Meet Your Buddy & Team Lunch. Please finish it this week.",
        "J1 is waiting on you for Meet Your Buddy & Team Lunch. Please finish it this",
    ],
    ids=["about whom", "which step", "made-up deadline", "wrong person", "cut off"],
)
def test_a_wrong_or_vague_message_is_replaced(ai, assignment, message):
    draft = _hr_draft(ai, assignment, "buddy", message)
    assert draft["source"] == "fallback"
    assert "Sneha is waiting on you for Meet Your Buddy & Team Lunch." in draft["message"]


@pytest.mark.parametrize(
    "words", ["so J1 can start on time", "and tell us soon", "as it is still open today"]
)
def test_normal_words_do_not_stop_a_message(ai, assignment, words):
    text = f"J1 is waiting on you for Meet Your Buddy & Team Lunch. Please finish it {words}."
    assert _hr_draft(ai, assignment, "buddy", text)["source"] == "groq"


def test_ai_corrects_its_own_message_before_anyone_sees_it(ai, assignment):
    bad = "J1 is waiting on you for Meet Your Buddy & Team Lunch. Please help her by Friday."
    good = "J1 is waiting on you for Meet Your Buddy & Team Lunch. Please finish it this week."
    answers = iter([bad, good])
    hr, sent = ai("Meera Nair", lambda r: _reply(r, {"message": next(answers), "evidence": ["F1"]}))
    path = f"/api/hr/joiners/{assignment('Sneha Iyer').id}/escalation-draft?send_to=buddy"
    draft = hr.post(path).json()["data"]
    assert (draft["source"], draft["message"]) == ("groq", good.replace("J1", "Sneha Iyer"))
    asked = sent[1].content.decode()
    assert len(sent) == 2
    assert 'Say \\"they\\"' in asked and "Use only days" in asked


def _support(ai, name, draft):
    manager, _ = ai("Ananya Sharma", (lambda r: _reply(r, draft)) if draft else None)
    joiners = manager.data("/manager/joiners")
    joiner = next(j["assignment_id"] for j in joiners if j["full_name"] == name)
    return manager.post(f"/api/manager/joiners/{joiner}/suggest-support").json()["data"]


def test_ai_also_words_a_regular_check_in(ai):
    draft = {"message": "Let us talk about how things are going.", "evidence": []}
    draft["reason"] = "A regular talk helps the joiner."
    suggestion = _support(ai, "Rohan Gupta", draft)
    assert (suggestion["source"], suggestion["message"]) == ("groq", draft["message"])


@pytest.mark.parametrize(
    "message",
    ["I am raising it with IT.", "I guarantee that Workspace & Systems Setup is done by Friday."],
    ids=["which task", "a promise"],
)
def test_support_that_is_vague_or_promises_too_much_is_replaced(ai, message):
    draft = {"message": message, "reason": "It helps the joiner.", "evidence": ["S1"]}
    suggestion = _support(ai, "Sneha Iyer", draft)
    assert suggestion["source"] == "fallback"
    assert "Workspace & Systems Setup" in suggestion["message"]


def test_a_step_someone_else_does_never_shows_made_up_work(ai, task, session):
    step = task("Sneha Iyer", "workspace_setup")
    step.definition.title = "Laptop Setup"  # So there is no company guide to it.
    session.execute(
        delete(TaskExplanation).where(TaskExplanation.template_task_id == step.template_task_id)
    )
    made_up = TaskGuide(
        about="Set up your laptop.",
        steps=[GuideStep(do="Install it", how="Now")],
        words=[],
        example_title="",
        example_text="",
        done="It works.",
    )
    save_guide(session, step.template_task_id, made_up, "groq")
    session.commit()

    joiner, sent = ai("Sneha Iyer", lambda request: httpx.Response(500))
    guide = joiner.post(f"/api/assistant/tasks/{step.id}/explain").json()["data"]
    assert (guide["source"], guide["degraded"], sent) == ("company", False, [])
    assert "done by IT support, not by you" in guide["about"]


def test_the_measuring_script_tells_apart_first_corrected_and_failed_answers():
    good = json.dumps(
        {"message": "Your step Team Plan is late. Please finish it this week.", "evidence": ["F1"]}
    )
    bad = good.replace("this week", "by Friday")

    class Fake:
        name = "groq"

        def __init__(self, *replies):
            self.replies = iter(replies)

        def complete(self, system, prompt, schema):
            reply = next(self.replies)
            if reply is None:
                raise ValueError("no answer")
            return reply

    todo = measure_ai.cases()[:1] * 4
    result = measure_ai.measure(Fake(good, bad, good, bad, bad, None), todo, pause=0)
    assert result.counts == {"first": 1, "corrected": 1, "not usable": 1, "no answer": 1}
    assert "2 of 3 answers usable" in measure_ai.report("groq", result)
