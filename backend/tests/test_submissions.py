"""Work sent for review says what was done, and only the right people can read it."""

import pytest
from sqlalchemy import select

from app.models import AuditLog
from app.models.enums import TaskStatus

NOTE = "I reviewed the pull request and left four comments."
LINK = "https://example.com/team/repository/pull/12"


@pytest.fixture
def started(session, task):
    """A step of Sneha Iyer's that is ready to send for review."""

    def start(key="job_training"):
        step = task("Sneha Iyer", key)
        assert step.definition.requires_review
        step.status = TaskStatus.IN_PROGRESS
        session.commit()
        return step

    return start


def _seen_by(client, step, path):
    return next(t for t in client.data(path)["tasks"] if t["id"] == str(step.id))["submission"]


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"text": "   "},
        {"text": "x" * 2001},
        {"text": NOTE, "link": "javascript:alert(1)"},
        {"text": NOTE, "link": "not a link"},
        {"link": LINK},
    ],
)
def test_an_empty_note_or_unsafe_link_is_refused(browser, session, started, body):
    step = started()
    assert browser("Sneha Iyer").change(f"/tasks/{step.id}/submit", body).status_code == 422
    session.refresh(step)
    assert (step.status, step.submission_note) == (TaskStatus.IN_PROGRESS, None)


def test_the_manager_reads_it_and_the_joiner_can_send_it_again(browser, started):
    step = started()
    joiner, manager = browser("Sneha Iyer"), browser("Ananya Sharma")
    path = f"/tasks/{step.id}"
    team = f"/manager/joiners/{step.assignment_id}"
    assert joiner.change(f"{path}/submit", {"text": NOTE, "link": LINK}).status_code == 200
    sent = _seen_by(manager, step, team)
    assert (sent["note"], sent["link"]) == (NOTE, LINK)
    assert sent["submitted_at"]

    assert manager.change(f"{path}/request_changes", {"text": "Explain more"}).status_code == 200
    # The earlier words are still there to improve, and the next version replaces them.
    assert _seen_by(joiner, step, "/me/journey")["note"] == NOTE
    assert joiner.change(f"{path}/submit", {"text": "Better", "link": " "}).status_code == 200
    sent = _seen_by(manager, step, team)
    assert (sent["note"], sent["link"]) == ("Better", None)


def test_only_the_approver_reads_it(browser, started):
    training = started()
    note = {"text": NOTE}
    joiner = browser("Sneha Iyer")
    hr, manager = browser("Meera Nair"), browser("Ananya Sharma")
    team = f"/manager/joiners/{training.assignment_id}"
    people = f"/hr/joiners/{training.assignment_id}"
    assert joiner.change(f"/tasks/{training.id}/submit", note).status_code == 200
    assert _seen_by(hr, training, people) is None

    posh = next(t for t in training.assignment.tasks if t.definition.is_compliance)
    joiner.change(f"/tasks/{posh.id}/start")
    assert joiner.change(f"/tasks/{posh.id}/submit", note).status_code == 200
    assert _seen_by(hr, posh, people)["note"] == NOTE
    assert _seen_by(manager, posh, team) is None


def test_the_audit_log_never_holds_the_words(browser, session, started):
    step = started()
    body = {"text": NOTE, "link": LINK}
    assert browser("Sneha Iyer").change(f"/tasks/{step.id}/submit", body).status_code == 200
    entries = session.scalars(select(AuditLog).where(AuditLog.entity_id == step.id)).all()
    assert "submit" in {e.action for e in entries}
    assert all(
        NOTE not in str(v) and LINK not in str(v)
        for e in entries
        for v in (e.before, e.after, e.reason)
    )
