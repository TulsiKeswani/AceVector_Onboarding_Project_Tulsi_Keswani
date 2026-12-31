"""A confidential check-in must leave no trace anywhere a manager can look."""

import json

import pytest

from app.models import PulseSurvey
from app.models.enums import SurveyVisibility, TaskStatus

SECRET = "SECRET my manager keeps cancelling our talks"


@pytest.fixture
def ready_for_day_30(session, assignment, task):
    """Aarav is past Day 30 and has not answered yet."""
    joiner = assignment("Aarav Mehta")
    session.delete(joiner.surveys[-1])
    step = task("Aarav Mehta", "survey_30")
    step.status, step.completed_at, step.completed_by = TaskStatus.NOT_STARTED, None, None
    session.flush()
    session.expire(joiner)
    return joiner


def _answer(browser, visibility, rating=1):
    body = {
        "checkpoint_day": 30,
        "rating": rating,
        "comment": SECRET,
        "visibility": visibility,
    }
    response = browser("Aarav Mehta").change("/me/surveys", body)
    assert response.status_code == 200, response.text


def _everything(manager, joiner_id):
    paths = (
        "overview",
        "feedback-insights",
        "joiners",
        "actions",
        "alerts",
        "notes",
        f"joiners/{joiner_id}",
    )
    return {path: manager.data(f"/manager/{path}") for path in paths}


def test_a_confidential_answer_changes_nothing_for_the_manager(browser, ready_for_day_30):
    manager = browser("Rahul Verma")
    before = _everything(manager, ready_for_day_30.id)
    _answer(browser, "hr_confidential_skip_manager")
    assert _everything(manager, ready_for_day_30.id) == before


def test_the_manager_cannot_probe_a_check_in_step(browser, ready_for_day_30, task):
    step = task("Aarav Mehta", "survey_30").id
    body = {"text": "Checking", "status": "in_progress", "due_date": "2099-01-01"}

    def replies():
        manager = browser("Rahul Verma")
        found = [manager.change(f"/tasks/{step}/{a}", body) for a in ("override", "extend")]
        return [(r.status_code, r.json()["error"]["message"]) for r in found]

    before = replies()
    _answer(browser, "hr_confidential_skip_manager")
    assert replies() == before
    assert {code for code, _ in before} == {403}


def test_the_managers_ai_is_never_told(ai, browser, ready_for_day_30):
    _answer(browser, "hr_confidential_skip_manager")
    manager, sent = ai("Rahul Verma", lambda _: pytest.fail("not reached"))
    manager.change("/manager/ask", {"question": "Who needs attention?"})
    text = " ".join(request.content.decode() for request in sent)
    assert sent
    assert "SECRET" not in text
    assert "check-in" not in text.lower()


def test_an_unnamed_answer_shows_the_manager_only_that_it_was_sent(browser, ready_for_day_30):
    manager = browser("Rahul Verma")
    before = _everything(manager, ready_for_day_30.id)
    _answer(browser, "anonymous")
    after = _everything(manager, ready_for_day_30.id)
    detail = after[f"joiners/{ready_for_day_30.id}"]
    sent = detail["surveys"][0]
    assert sent.pop("created_at")
    assert sent == {"checkpoint_day": 30, "rating": None, "blocker_tag": None, "comment": None}
    # No warning, alert or status that would tell them the answer was a low one.
    assert after["alerts"] == before["alerts"]
    assert "pulse_low" not in json.dumps(after)
    assert "SECRET" not in json.dumps(after)


def test_the_managers_ai_never_sees_an_unnamed_answer(ai, browser, ready_for_day_30):
    _answer(browser, "anonymous")
    manager, sent = ai("Rahul Verma", lambda _: pytest.fail("not reached"))
    manager.change("/manager/ask", {"question": "How was their check-in?"})
    facts = " ".join(request.content.decode() for request in sent)
    assert sent and "SECRET" not in facts and "rated" not in facts.lower()


def test_a_shared_answer_reaches_the_manager(browser, ready_for_day_30):
    _answer(browser, "share_with_hr", rating=2)
    detail = browser("Rahul Verma").data(f"/manager/joiners/{ready_for_day_30.id}")
    assert detail["surveys"][0]["comment"] == SECRET
    assert detail["completion_percent"] == 77
    assert "pulse_low" in {s["code"] for s in detail["signals"]}


@pytest.mark.parametrize("choice", [{}, {"visibility": "everyone"}, {"visibility": "private"}])
def test_the_joiner_must_choose_who_reads_it(browser, ready_for_day_30, choice):
    """Nothing is chosen for them, and an answer that nobody reads can no longer be sent."""
    body = {"checkpoint_day": 30, "rating": 3, **choice}
    assert browser("Aarav Mehta").change("/me/surveys", body).status_code == 422


def test_an_earlier_private_answer_stays_closed(browser, session, ready_for_day_30):
    old = PulseSurvey(checkpoint_day=30, rating=1, comment=SECRET)
    ready_for_day_30.surveys.append(old)
    session.flush()
    assert old.visibility == SurveyVisibility.PRIVATE
    hr = browser("Meera Nair")
    pages = [hr.data(f"/hr/joiners/{ready_for_day_30.id}"), hr.data("/hr/feedback-insights")]
    pages.append(_everything(browser("Rahul Verma"), ready_for_day_30.id))
    assert "SECRET" not in json.dumps(pages)


def test_the_average_counts_a_confidential_answer(browser, ready_for_day_30):
    _answer(browser, "hr_confidential_skip_manager", rating=1)
    surveys = browser("Meera Nair").data("/hr/overview")["surveys"]
    assert (surveys["responses"], surveys["average"]) == (4, 3.0)  # 1, 5, 2 and 4.


def test_other_people_never_see_a_confidential_answer(browser, ready_for_day_30):
    _answer(browser, "hr_confidential_skip_manager")
    buddy = json.dumps(browser("Karan Joshi").data("/mentoring"))
    assert "SECRET" not in buddy
