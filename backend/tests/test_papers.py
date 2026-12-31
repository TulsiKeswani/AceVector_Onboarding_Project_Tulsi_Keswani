"""Joining papers: the joiner is told first, HR sets how long, and then the files go."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from app.api.deps import SESSION_COOKIE
from app.core.security import create_token
from app.models import AuditLog, CompanySettings, JoinerDocument, User
from app.models.enums import TaskStatus
from app.services import papers
from app.storage.client import Storage
from tests.test_documents import HR, JOINER, MANAGER, PAPERS, step, upload  # noqa: F401
from tests.test_sharing import files  # noqa: F401


def test_the_joiner_reads_how_papers_are_used_before_the_first_upload(browser, session, step):  # noqa: F811
    step.assignment.papers_notice_at = None
    session.commit()
    joiner = browser(JOINER)
    assert joiner.data("/me/journey")["papers"] == {"read": False, "keep_days": 90}
    refused = upload(joiner, step, PAPERS[0])
    assert refused.status_code == 409
    assert "read how your documents are used" in refused.json()["error"]["message"]
    # What they were shown has changed meanwhile, so they have to read it again.
    assert joiner.change("/me/papers-notice", {"keep_days": 30}).status_code == 422
    assert joiner.change("/me/papers-notice", {"keep_days": 90}).status_code == 200
    assert joiner.data("/me/journey")["papers"]["read"]
    assert upload(joiner, step, PAPERS[0]).status_code == 200
    log = session.scalars(select(AuditLog).where(AuditLog.action == "papers_notice")).one()
    assert log.after == {"keep_papers_days": 90}


@pytest.fixture
def hr(browser, session, settings):
    """HR who signed in with a password. The sample account cannot change these settings."""
    person = browser(HR)
    user = session.scalars(select(User).where(User.full_name == HR)).one()
    token = create_token(user.id, settings, with_password=True)
    person.cookies.set(SESSION_COOKIE, token, path="/api")
    return person


@pytest.fixture
def kept(session, step, settings):  # noqa: F811
    """One checked paper of someone whose 90 days ended the given number of days ago."""
    papers_row = JoinerDocument(
        task_id=step.id,
        name=PAPERS[0],
        storage_key="documents/x/y",
        file_name="My ID.pdf",
        content_type="application/pdf",
        size_bytes=9,
    )

    def make(ended_days_ago, status=TaskStatus.COMPLETED):
        step.assignment.joining_date = settings.today() - timedelta(days=90 + ended_days_ago)
        step.status = status
        step.submitted_at = datetime.now(UTC)
        step.completed_at = datetime.now(UTC) if status == TaskStatus.COMPLETED else None
        rule = session.scalars(select(CompanySettings)).one()
        rule.papers_changed_at = datetime.now(UTC) - timedelta(days=400)
        session.add(papers_row)
        session.commit()
        return papers_row

    return make


@pytest.fixture
def run(session, settings):
    def go(answer=204):
        asked = []

        def reply(request):
            asked.append(request.method)
            return httpx.Response(answer)

        changes = {
            "storage_endpoint": "https://s3.test-1.example.com",
            "storage_bucket": "b",
            "storage_key_id": "k",
            "storage_secret_key": "s",
        }
        config = type(settings)(**(settings.model_dump() | changes))
        http = httpx.Client(transport=httpx.MockTransport(reply))
        return papers.delete_due(session, Storage(http, config), config)

    return go


def test_the_file_goes_and_the_record_stays(browser, session, kept, run, step):  # noqa: F811
    paper = kept(90)
    assert run() == 1
    session.refresh(paper)
    assert paper.deleted_at is not None and "My ID" not in paper.file_name
    shown = next(
        t
        for t in browser(HR).data(f"/hr/joiners/{step.assignment_id}")["tasks"]
        if t["id"] == str(step.id)
    )["documents"]
    assert [(d["name"], d["deleted_at"] is not None) for d in shown] == [(PAPERS[0], True)]
    assert browser(HR).get(f"/api/files/{paper.id}").status_code == 404
    log = session.scalars(select(AuditLog).where(AuditLog.action == "paper_deleted")).one()
    assert (log.actor_id, log.actor_role) == (None, "system")
    assert run() == 0


@pytest.mark.parametrize(
    ("ended", "status"), [(89, TaskStatus.COMPLETED), (300, TaskStatus.SUBMITTED)]
)
def test_nothing_goes_early_or_before_hr_checked_it(kept, run, ended, status):
    kept(ended, status)
    assert run() == 0


def test_a_file_that_cannot_be_deleted_now_is_tried_again(session, kept, run):
    paper = kept(100)
    assert run(answer=500) == 0
    session.refresh(paper)
    assert paper.deleted_at is None
    assert run() == 1


def test_a_shorter_time_gives_hr_seven_days(hr, kept, run, settings):
    kept(40)
    assert hr.data("/hr/settings")["leaving"] == []
    assert hr.change("/hr/settings/papers", {"days": 30}).status_code == 200
    (row,) = hr.data("/hr/settings")["leaving"]
    assert (row["full_name"], row["papers"]) == (JOINER, 1)
    assert row["deletes_on"] == (settings.today() + timedelta(days=7)).isoformat()
    assert run() == 0


def test_hr_can_keep_papers_longer_with_a_reason(hr, session, kept, run, settings, step):  # noqa: F811
    kept(95)
    path = f"/hr/joiners/{step.assignment_id}/keep-papers"
    until = settings.today() + timedelta(days=20)
    assert hr.change(path, {"until": until.isoformat(), "reason": " "}).status_code == 422
    past = {"until": settings.today().isoformat(), "reason": "An open question"}
    assert hr.change(path, past).status_code == 422
    body = {"until": until.isoformat(), "reason": "An open question"}
    assert hr.change(path, body).status_code == 200
    assert hr.data("/hr/settings")["leaving"] == []
    assert run() == 0
    log = session.scalars(select(AuditLog).where(AuditLog.action == "keep_papers")).one()
    assert log.reason == "An open question"


def test_a_removed_persons_papers_go_after_the_same_time(session, kept, run, step):  # noqa: F811
    kept(-60, TaskStatus.SUBMITTED)
    step.assignment.status, step.assignment.removal_reason = "removed", "Left"
    step.assignment.removed_at = datetime.now(UTC) - timedelta(days=91)
    session.commit()
    assert run() == 1


def test_only_hr_with_a_password_changes_the_time(browser, hr):
    for who in (JOINER, MANAGER):
        assert browser(who).get("/api/hr/settings").status_code == 403
    for who in (JOINER, MANAGER, HR):
        assert browser(who).change("/hr/settings/papers", {"days": 30}).status_code == 403
    assert not browser(HR).data("/hr/settings")["can_change"]
    assert hr.data("/hr/settings")["can_change"]
    assert hr.change("/hr/settings/papers", {"days": 7}).status_code == 422
