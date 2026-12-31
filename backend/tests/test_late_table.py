"""The table of late steps on a candidate's page: why each is late, and one message to move it."""

from datetime import UTC, datetime, timedelta

import pytest

from app.models import AuditLog
from app.models.enums import DelayCause, TaskParty, TaskStatus
from app.services.escalations import words_for_step


@pytest.fixture
def hr(browser):
    return browser("Meera Nair")


@pytest.fixture
def page(hr, assignment):
    return lambda name="Sneha Iyer": hr.data(f"/hr/joiners/{assignment(name).id}")


@pytest.fixture
def send(hr, assignment):
    def _send(row, **changes):
        body = {
            "send_to": row["owner"],
            "task_id": row["task_id"],
            "reason": "Late step",
            "message": row["message"] or "Please look at this",
            "send_now": True,
        }
        path = f"/hr/joiners/{assignment('Sneha Iyer').id}/escalations"
        return hr.change(path, body | changes)

    return _send


@pytest.fixture
def step(assignment):
    """A session that the manager holds or arranges for Sneha."""
    return next(
        t
        for t in assignment("Sneha Iyer").tasks
        if t.definition.needs_session
        and not t.definition.is_compliance
        and t.definition.accountable == TaskParty.MANAGER
        and t.definition.responsible in (TaskParty.MANAGER, TaskParty.JOINER)
    )


@pytest.fixture
def for_manager(page, step, session, settings):
    """It waits on the manager, as nobody has set a time."""
    step.status, step.completed_at = TaskStatus.NOT_STARTED, None
    step.session_at = step.session_place = None
    step.due_date = settings.today() - timedelta(days=2)
    session.commit()
    return lambda: next(r for r in page()["late"] if r["task_id"] == str(step.id))


def test_every_late_step_has_a_reason_and_an_owner(page):
    for name in ("Sneha Iyer", "Priya Nair", "Kabir Malhotra"):
        found = page(name)
        late = [t for t in found["tasks"] if t["is_overdue"]]
        assert {r["task_id"] for r in found["late"]} == {t["id"] for t in late}
        waits = {t["id"]: t["waiting_on"] for t in late}
        for row in found["late"]:
            assert row["owner"] == waits[row["task_id"]]
            assert row["days_late"] > 0
            # HR and IT steps are HR's own work, so there is nobody to write to.
            assert row["owner"] not in ("hr", "it") or row["message"] is None


def test_mandatory_steps_come_first(page):
    found = page()
    mandatory = {t["id"]: t["is_compliance"] for t in found["tasks"]}
    order = [mandatory[r["task_id"]] for r in found["late"]]
    assert order == sorted(order, reverse=True)
    assert any(order)


def test_the_message_asks_for_exactly_what_is_missing(task):
    step = task("Sneha Iyer", "business_orientation")
    title = step.definition.title

    def words(cause, party=TaskParty.MANAGER):
        return words_for_step(step, party, cause)

    assert words(DelayCause.NO_TIME) == (
        f"{title} for Sneha has no time yet. Please set one this week."
    )
    assert "check it" in words(DelayCause.NOT_CHECKED)
    assert "share it" in words(DelayCause.NOT_GIVEN)
    assert words(DelayCause.SENT_BACK, TaskParty.JOINER).startswith("Hello Sneha, changes were")
    for cause in DelayCause:
        assert words(cause, TaskParty.IT) is None
    for cause in (DelayCause.NO_BUDDY, DelayCause.CANNOT_SIGN_IN, DelayCause.SESSION_AHEAD):
        assert words(cause) is None


def test_one_click_sends_it_to_the_right_person_and_is_recorded(
    browser, for_manager, send, session
):
    row = for_manager()
    assert (row["owner"], row["cause"], row["messaged_at"]) == ("manager", "no_time", None)
    saved = send(row).json()["data"]
    assert saved["status"] == "sent"
    assert for_manager()["messaged_at"]
    notes = browser("Ananya Sharma").data("/manager/notes")
    assert [n["body"] for n in notes].count(row["message"]) == 1
    actions = session.query(AuditLog.action).where(AuditLog.entity_id == saved["id"]).all()
    assert {a for (a,) in actions} == {"open", "approve"}


def test_nobody_is_written_to_twice_about_one_step(for_manager, page, send):
    def drafts():
        return [
            e
            for e in page()["escalations"]
            if e["status"] == "pending" and e["send_to"] == "manager"
        ]

    row = for_manager()
    title = next(t["title"] for t in page()["tasks"] if t["id"] == row["task_id"])
    assert any(title in e["tasks"] for e in drafts())
    send(row)
    # Read twice, as the queue is brought up to date when HR looks.
    for _ in range(2):
        assert not any(title in e["tasks"] for e in drafts() if e["kind"] != "raised_by_hr")


def test_all_late_steps_of_one_person_are_one_message(for_manager, page, send, hr, session, step):
    """The table writes about one step. Below it, each person gets one message about all of them."""
    others = [
        t
        for t in step.assignment.tasks
        if t.definition.responsible == TaskParty.MANAGER and not t.definition.is_compliance
    ][:3]
    for task in others:
        task.status, task.completed_at = TaskStatus.NOT_STARTED, None
        task.due_date = step.due_date
    session.commit()
    row = for_manager()

    def cards():
        return {c["receiver_name"]: c for c in page()["messages"]}

    found = page()
    assert len(cards()) == len(found["messages"])
    (part,) = cards()["Ananya Sharma"]["parts"]
    titles = {t["id"]: t["title"] for t in found["tasks"]}
    theirs = [titles[r["task_id"]] for r in found["late"] if r["owner"] == "manager"]
    assert len(theirs) > 2
    assert all(part["message"].count(title) == 1 for title in theirs)

    # A step HR writes about from the table leaves the combined message, and only that one.
    send(row)
    text = cards()["Ananya Sharma"]["parts"][0]["message"]
    said = titles[row["task_id"]]
    assert said not in text
    assert all(title in text for title in theirs if title != said)

    card = cards()["Ananya Sharma"]
    body = {
        "receiver_id": card["receiver_id"],
        "parts": [{k: p[k] for k in ("item_ids", "message")} for p in card["parts"]],
    }
    assert hr.change("/hr/messages/send", body).status_code == 200
    assert "Ananya Sharma" not in cards()


def test_a_draft_can_still_wait_for_approval(for_manager, send):
    assert send(for_manager(), send_now=False).json()["data"]["status"] == "pending"
    assert for_manager()["messaged_at"] is None


def test_a_message_that_no_longer_fits_is_not_sent(for_manager, send, session, step, task):
    row = for_manager()
    assert send(row, send_to="joiner").status_code == 409
    assert send(row, task_id="00000000-0000-0000-0000-000000000000").status_code == 404
    # Another joiner's step.
    other = str(task("Kabir Malhotra", "business_orientation").id)
    assert send(row, task_id=other).status_code == 404
    step.status, step.completed_at = TaskStatus.COMPLETED, datetime.now(UTC)
    session.commit()
    assert send(row).status_code == 409
