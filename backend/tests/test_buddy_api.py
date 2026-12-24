import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models import AuditLog


def _soon(hours=30):
    return (datetime.now(UTC) + timedelta(hours=hours)).isoformat()


def test_question_and_answer(browser, session):
    joiner, buddy = browser("Aarav Mehta"), browser("Karan Joshi")
    asked = joiner.change("/me/buddy/questions", {"question": "  SECRET-QUESTION  "})
    question = asked.json()["data"]["id"]
    seen = buddy.data("/mentoring")["joiners"][0]["questions"][0]
    assert (seen["id"], seen["question"]) == (question, "SECRET-QUESTION")

    path = f"/mentoring/questions/{question}/answer"
    assert browser("Isha Menon").change(path, {"answer": "Hi"}).status_code == 404
    assert browser("Rahul Verma").change(path, {"answer": "Hi"}).status_code == 404
    assert buddy.change(path, {"answer": "SECRET-ANSWER"}).status_code == 200
    assert joiner.data("/me/buddy")["questions"][0]["answer"] == "SECRET-ANSWER"
    logs = session.scalars(select(AuditLog)).all()
    assert "SECRET" not in str([(x.before, x.after, x.reason) for x in logs])


@pytest.mark.parametrize("question", ["", "   ", "x" * 2001])
def test_empty_or_huge_questions_are_refused(browser, question):
    response = browser("Aarav Mehta").change("/me/buddy/questions", {"question": question})
    assert response.status_code == 422


def test_buddy_view_is_limited(browser):
    view = browser("Divya Rao").data("/mentoring")
    assert {j["full_name"] for j in view["joiners"]} == {"Rohan Gupta", "Sneha Iyer"}
    text = json.dumps(view)
    for hidden in ("percent", "rating", "waiting for system access", "clear notes", "POSH", "pace"):
        assert hidden not in text
    titles = {t["title"] for j in view["joiners"] for t in j["tasks"]}
    assert titles == {"Manager & Buddy Calls", "Meet Your Buddy & Team Lunch"}


def test_buddy_completes_their_own_task(browser):
    buddy = browser("Isha Menon")
    joiner = buddy.data("/mentoring")["joiners"][0]
    lunch = next(t for t in joiner["tasks"] if t["title"].startswith("Meet"))
    for action in ("start", "complete"):
        assert buddy.change(f"/tasks/{lunch['id']}/{action}").status_code == 200
    assert browser("Priya Nair").data("/me/journey")["completion_percent"] == 50


def test_booking_and_confirming_a_call(browser):
    joiner, buddy = browser("Rohan Gupta"), browser("Divya Rao")
    slots = joiner.data("/me/buddy")["open_slots"]
    booked = joiner.change("/me/buddy/calls", {"slot_id": slots[0]["id"]})
    call = booked.json()["data"]
    assert call["status"] == "pending"

    # The same time is gone for the buddy's other joiner, and one call at a time is enough.
    other = browser("Sneha Iyer")
    assert slots[0]["id"] not in {s["id"] for s in other.data("/me/buddy")["open_slots"]}
    assert other.change("/me/buddy/calls", {"slot_id": slots[0]["id"]}).status_code == 409
    assert joiner.change("/me/buddy/calls", {"slot_id": slots[1]["id"]}).status_code == 409

    path = f"/mentoring/calls/{call['id']}"
    assert browser("Karan Joshi").change(f"{path}/confirm").status_code == 404
    assert buddy.change(f"{path}/confirm").json()["data"]["status"] == "confirmed"
    assert buddy.change(f"{path}/confirm").status_code == 409
    assert buddy.change(f"{path}/reschedule").status_code == 200
    # The joiner can now choose another time.
    assert joiner.change("/me/buddy/calls", {"slot_id": slots[1]["id"]}).status_code == 200


def test_cannot_book_someone_elses_buddy(browser):
    slot = browser("Aarav Mehta").data("/me/buddy")["open_slots"][0]["id"]
    assert browser("Priya Nair").change("/me/buddy/calls", {"slot_id": slot}).status_code == 409


def test_joiner_without_a_buddy(browser, session, assignment):
    assignment("Priya Nair").buddy_id = None
    session.commit()
    client = browser("Priya Nair")
    assert client.data("/me/support")["buddy"] is None
    assert client.data("/me/buddy")["open_slots"] == []
    assert client.change("/me/buddy/questions", {"question": "Hello?"}).status_code == 422


def test_managing_call_times(browser):
    buddy = browser("Karan Joshi")
    added = buddy.change("/mentoring/slots", {"starts_at": _soon(), "minutes": 30})
    assert added.status_code == 200
    overlap = buddy.change("/mentoring/slots", {"starts_at": _soon(30.2), "minutes": 30})
    assert overlap.status_code == 409
    for bad in (_soon(-1), _soon(24 * 40), "2099-01-01T10:00:00"):
        assert buddy.change("/mentoring/slots", {"starts_at": bad}).status_code == 422
    path = f"/mentoring/slots/{added.json()['data']['id']}"
    assert browser("Isha Menon").send_change("DELETE", path).status_code == 404
    assert buddy.send_change("DELETE", path).status_code == 200


def test_requested_times_cannot_be_removed(browser):
    joiner = browser("Aarav Mehta")
    slot = joiner.data("/me/buddy")["open_slots"][0]["id"]
    joiner.change("/me/buddy/calls", {"slot_id": slot})
    response = browser("Karan Joshi").send_change("DELETE", f"/mentoring/slots/{slot}")
    assert response.status_code == 409


def test_only_buddies_can_offer_times(browser):
    response = browser("Aarav Mehta").change("/mentoring/slots", {"starts_at": _soon()})
    assert response.status_code == 404


def test_a_new_buddy_never_sees_earlier_questions(browser, session, assignment, actor):
    joiner, before, after = browser("Priya Nair"), browser("Isha Menon"), browser("Karan Joshi")
    question = before.data("/mentoring")["joiners"][0]["questions"][0]["id"]
    assignment("Priya Nair").buddy_id = actor("Karan Joshi").id
    session.flush()

    moved = after.data("/mentoring")["joiners"]
    assert next(j for j in moved if j["full_name"] == "Priya Nair")["questions"] == []
    path = f"/mentoring/questions/{question}/answer"
    assert after.change(path, {"answer": "Hi"}).status_code == 404
    assert before.data("/mentoring")["joiners"] == []
    assert len(joiner.data("/me/buddy")["questions"]) == 1
