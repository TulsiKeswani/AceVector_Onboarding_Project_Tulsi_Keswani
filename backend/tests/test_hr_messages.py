"""HR's To do page: one message for each person, sent once, and followed until it is resolved."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models import AuditLog, Escalation, HrManagerNote, PulseSurvey, RiskAlert
from app.models.enums import AlertStatus, SurveyVisibility, TaskStatus

SECRET = "SECRET words about my manager"


@pytest.fixture
def hr(browser):
    return browser("Meera Nair")


@pytest.fixture
def no_buddy(session, assignment):
    """Sneha has no buddy, so her manager is the one to choose, and holds up the lunch."""
    joiner = assignment("Sneha Iyer")
    joiner.buddy_id = None
    session.commit()
    return joiner


def _cards(hr):
    return {c["receiver_name"]: c for c in hr.data("/hr/messages?limit=100")}


def _body(card, **changes):
    parts = [{"item_ids": p["item_ids"], "message": p["message"]} for p in card["parts"]]
    return {"receiver_id": card["receiver_id"], "parts": parts} | changes


def _sent(hr):
    return hr.data("/hr/messages/sent?limit=100")


def test_each_person_has_one_card_and_nothing_is_said_twice(hr):
    data = hr.data("/hr/messages?limit=100")
    receivers = [c["receiver_id"] for c in data]
    assert len(set(receivers)) == len(receivers)
    assert [c["urgent"] for c in data] == sorted((c["urgent"] for c in data), reverse=True)
    sneha = _cards(hr)["Sneha Iyer"]
    # Two drafts, one about mandatory training and one about other work, read as one message.
    (part,) = sneha["parts"]
    assert (sneha["urgent"], len(part["item_ids"]), part["can_use_ai"]) == (True, 2, True)
    assert part["message"].count("POSH & PII Training") == 2  # Named once, and once as mandatory.
    assert part["message"].count("People Operations Training") == 1
    assert part["message"].count("Hello Sneha") == 1


def test_everything_about_a_manager_is_one_message(hr, browser, session, no_buddy):
    card = _cards(hr)["Ananya Sharma"]
    (part,) = card["parts"]
    assert "Meet Your Buddy & Team Lunch" in part["message"]
    assert "does not have a buddy yet" in part["message"]
    answer = hr.change("/hr/messages/send", _body(card), key="press-once-1")
    assert answer.status_code == 200, answer.text
    assert hr.change("/hr/messages/send", _body(card), key="press-once-1").status_code == 200
    notes = browser("Ananya Sharma").data("/manager/notes")
    assert [n["body"] for n in notes] == [part["message"]]
    assert "Ananya Sharma" not in _cards(hr)
    actions = [
        a
        for x in part["item_ids"]
        for a in session.scalars(select(AuditLog.action).where(AuditLog.entity_id == x))
    ]
    assert actions.count("approve") == 2

    (row,) = [m for m in _sent(hr) if m["receiver_name"] == "Ananya Sharma"]
    assert (row["status"], row["read"], row["sent_by"]) == ("sent", False, "Meera Nair")
    browser("Ananya Sharma").change(f"/manager/notes/{notes[0]['id']}/read")
    (row,) = [m for m in _sent(hr) if m["receiver_name"] == "Ananya Sharma"]
    assert row["read"] is True
    done = hr.change(f"/hr/escalations/{row['id']}/resolve", {"note": "They chose one"})
    assert done.status_code == 200
    (row,) = [m for m in _sent(hr) if m["receiver_name"] == "Ananya Sharma"]
    assert (row["status"], row["resolution"]) == ("resolved", "They chose one")
    assert "Ananya Sharma" not in _cards(hr)


def test_a_missing_buddy_stays_open_when_the_late_steps_are_done(
    hr, session, assignment, no_buddy, task
):
    hr.change("/hr/messages/send", _body(_cards(hr)["Ananya Sharma"]))
    lunch = task("Sneha Iyer", "meet_buddy_team")
    lunch.status, lunch.completed_at = TaskStatus.COMPLETED, datetime.now(UTC)
    session.commit()

    def state():
        return [m["status"] for m in _sent(hr) if m["receiver_name"] == "Ananya Sharma"]

    assert state() == ["sent"]
    no_buddy.buddy_id = assignment("Priya Nair").buddy_id
    session.commit()
    _cards(hr)
    assert state() == ["resolved"]
    # If the buddy leaves later, that is new, and HR hears of it again.
    no_buddy.buddy_id = None
    session.commit()
    assert "does not have a buddy yet" in _cards(hr)["Ananya Sharma"]["parts"][0]["message"]


def test_resolving_one_message_leaves_all_others_open(hr):
    cards = _cards(hr)
    for name in ("Sneha Iyer", "Divya Rao"):
        assert hr.change("/hr/messages/send", _body(cards[name])).status_code == 200
    first, second = _sent(hr)
    hr.change(f"/hr/escalations/{first['id']}/resolve", {"note": "Done"})
    assert {m["id"]: m["status"] for m in _sent(hr)} == {
        first["id"]: "resolved",
        second["id"]: "sent",
    }


def test_the_joiner_gets_it_once_and_it_is_not_prepared_again(hr, browser):
    card = _cards(hr)["Sneha Iyer"]
    parts = [{"item_ids": card["parts"][0]["item_ids"], "message": "Please finish both."}]
    assert hr.change("/hr/messages/send", _body(card, parts=parts)).status_code == 200
    assert "Sneha Iyer" not in _cards(hr)
    joiner = browser("Sneha Iyer")
    assert [n["body"] for n in joiner.data("/me/support")["hr_notes"]] == ["Please finish both."]
    assert browser("Ananya Sharma").data("/manager/notes") == []
    assert [m["read"] for m in _sent(hr)] == [False]


def test_a_manager_with_two_joiners_has_one_card(hr, browser, session, assignment, no_buddy):
    other = assignment("Kabir Malhotra")
    other.manager_id, other.buddy_id = no_buddy.manager_id, None
    session.commit()
    card = _cards(hr)["Ananya Sharma"]
    assert [p["joiner_name"] for p in card["parts"]] == ["Kabir Malhotra", "Sneha Iyer"]
    assert hr.change("/hr/messages/send", _body(card)).status_code == 200
    notes = browser("Ananya Sharma").data("/manager/notes")
    assert {n["body"] for n in notes} == {p["message"] for p in card["parts"]}


def test_nothing_goes_to_a_manager_who_came_later(hr, browser, session, assignment, no_buddy):
    card = _cards(hr)["Ananya Sharma"]
    no_buddy.manager_id = assignment("Aarav Mehta").manager_id
    session.commit()
    answer = hr.change("/hr/messages/send", _body(card))
    assert answer.status_code == 409
    assert "Please refresh" in answer.json()["error"]["message"]
    assert session.scalars(select(HrManagerNote)).all() == []


def test_one_stale_part_stops_the_whole_message(hr, session, assignment, no_buddy):
    other = assignment("Kabir Malhotra")
    other.manager_id, buddy, other.buddy_id = no_buddy.manager_id, other.buddy_id, None
    session.commit()
    card = _cards(hr)["Ananya Sharma"]
    other.buddy_id = buddy
    session.commit()
    answer = hr.change("/hr/messages/send", _body(card))
    assert (answer.status_code, "was sent" in answer.text) == (409, True)
    assert session.scalars(select(HrManagerNote)).all() == []


def test_two_hr_people_cannot_both_send(hr, no_buddy):
    card = _cards(hr)["Ananya Sharma"]
    assert hr.change("/hr/messages/send", _body(card)).status_code == 200
    assert hr.change("/hr/messages/send", _body(card)).status_code == 409
    items = card["parts"][0]["item_ids"]
    gone = hr.change("/hr/messages/dismiss", {"item_ids": items, "note": "No"})
    assert gone.status_code == 409


def test_a_dismissed_reminder_does_not_return(hr, session, no_buddy):
    items = _cards(hr)["Ananya Sharma"]["parts"][0]["item_ids"]
    assert hr.change("/hr/messages/dismiss", {"item_ids": items}).status_code == 422
    body = {"item_ids": items, "note": "They are choosing one today"}
    assert hr.change("/hr/messages/dismiss", body).status_code == 200
    assert "Ananya Sharma" not in _cards(hr)
    kept = session.scalars(select(Escalation).where(Escalation.id.in_(items))).all()
    assert {(i.status, i.resolution) for i in kept} == {("dismissed", body["note"])}


def test_an_alert_enters_after_two_days_and_ends_when_answered(hr, session, assignment):
    hr.data("/hr/joiners")
    sneha = assignment("Sneha Iyer").id
    alert = session.scalars(select(RiskAlert).where(RiskAlert.assignment_id == sneha)).one()
    assert "Ananya Sharma" not in _cards(hr)
    alert.created_at = datetime.now(UTC) - timedelta(days=3)
    session.commit()
    assert "open alert for Sneha" in _cards(hr)["Ananya Sharma"]["parts"][0]["message"]
    alert.status = AlertStatus.SUPPORT_SENT
    session.commit()
    assert "Ananya Sharma" not in _cards(hr)


def test_a_confidential_item_is_never_part_of_it(hr, browser, session, assignment, no_buddy):
    no_buddy.surveys.append(
        PulseSurvey(
            checkpoint_day=14,
            rating=1,
            comment=SECRET,
            visibility=SurveyVisibility.HR_CONFIDENTIAL,
        )
    )
    session.commit()
    written = browser("Sneha Iyer").change("/me/hr-messages", {"message": SECRET})
    assert written.status_code == 200
    cards = hr.data("/hr/messages?limit=100")
    assert "confidence" not in str(cards) and "SECRET" not in str(cards)
    secret = hr.data("/hr/escalations?confidential=true&limit=100")
    assert len(secret) == 2 and all(i["confidential"] for i in secret)
    assert not any(i["confidential"] for i in hr.data("/hr/escalations?confidential=false"))
    # Not even by asking for it by hand.
    parts = [{"item_ids": [secret[0]["id"]], "message": "Hello"}]
    body = {"receiver_id": str(no_buddy.manager_id), "parts": parts}
    assert hr.change("/hr/messages/send", body).status_code == 422
    assert browser("Ananya Sharma").data("/manager/notes") == []


def test_a_shared_low_check_in_is_a_message_of_its_own(hr, session, no_buddy):
    no_buddy.surveys.append(
        PulseSurvey(checkpoint_day=14, rating=1, visibility=SurveyVisibility.SHARE_WITH_HR)
    )
    session.commit()
    card = _cards(hr)["Ananya Sharma"]
    late, check_in = sorted(card["parts"], key=lambda p: "rated" in p["message"])
    assert card["urgent"] and "rated" not in late["message"]
    assert check_in["can_use_ai"] is False
    mixed = [{"item_ids": late["item_ids"] + check_in["item_ids"], "message": "Both"}]
    assert hr.change("/hr/messages/send", _body(card, parts=mixed)).status_code == 422


def test_hrs_own_words_are_kept_and_not_repeated(hr, assignment):
    joiner = assignment("Sneha Iyer").id
    raised = {"reason": "Late", "message": "Please set a lunch date.", "send_to": "buddy"}
    hr.change(f"/hr/joiners/{joiner}/escalations", raised)
    (part,) = _cards(hr)["Divya Rao"]["parts"]
    assert (len(part["item_ids"]), part["message"]) == (2, "Please set a lunch date.")


def test_hrs_own_draft_closes_when_it_can_no_longer_be_sent(hr, session, assignment, task):
    """Otherwise one old draft would hold back everything else on the card."""
    joiner = assignment("Sneha Iyer").id
    raised = {"reason": "Late", "message": "Please set a lunch date.", "send_to": "buddy"}
    hr.change(f"/hr/joiners/{joiner}/escalations", raised)
    lunch = task("Sneha Iyer", "meet_buddy_team")
    lunch.status, lunch.completed_at = TaskStatus.COMPLETED, datetime.now(UTC)
    session.commit()
    assert "Divya Rao" not in _cards(hr)
    kept = session.scalars(select(Escalation).where(Escalation.source == "hr")).one()
    assert (kept.status, kept.sent_at) == ("resolved", None)


def test_texts_that_do_not_fit_together_stay_apart(hr, assignment):
    path = f"/hr/joiners/{assignment('Sneha Iyer').id}/escalations"
    for letter in "ab":
        hr.change(path, {"reason": "Late", "message": letter * 1500, "send_to": "buddy"})
    parts = _cards(hr)["Divya Rao"]["parts"]
    assert len(parts) == 3 and all(len(p["message"]) <= 2000 for p in parts)


def test_what_hr_wrote_directly_is_listed_too(hr, assignment):
    manager = str(assignment("Sneha Iyer").manager_id)
    hr.change("/hr/notes", {"manager_id": manager, "body": "Thank you for your help."})
    (row,) = _sent(hr)
    assert (row["message"], row["status"], row["joiner_name"]) == (
        "Thank you for your help.",
        None,
        None,
    )


def test_the_sent_list_turns_pages_with_open_ones_first(hr):
    for card in _cards(hr).values():
        assert hr.change("/hr/messages/send", _body(card)).status_code == 200
    rows = _sent(hr)
    hr.change(f"/hr/escalations/{rows[0]['id']}/resolve", {"note": "Done"})
    after = _sent(hr)
    assert after[-1]["id"] == rows[0]["id"]
    pages = [hr.data(f"/hr/messages/sent?limit=1&offset={n}")[0]["id"] for n in range(len(rows))]
    assert pages == [m["id"] for m in after]


@pytest.mark.parametrize(
    "parts", [[], [{"item_ids": [], "message": "Hi"}], [{"item_ids": ["x"], "message": "Hi"}]]
)
def test_a_malformed_message_is_refused(hr, no_buddy, parts):
    card = _cards(hr)["Ananya Sharma"]
    assert hr.change("/hr/messages/send", _body(card, parts=parts)).status_code == 422
    twice = card["parts"][0]["item_ids"][:1] * 2
    body = _body(card, parts=[{"item_ids": twice, "message": "Hi"}])
    assert hr.change("/hr/messages/send", body).status_code == 422
