"""Files from the joiner: what a step asks for, who can open them, and when they can be sent."""

import uuid
from datetime import UTC, datetime
from urllib.parse import quote

import pytest
from sqlalchemy import select

from app.core.settings import Settings
from app.models import AuditLog, JoinerDocument
from app.models.enums import TaskStatus
from tests.test_sharing import PDF, files  # noqa: F401

JOINER, MANAGER, BUDDY, HR = "Sneha Iyer", "Ananya Sharma", "Divya Rao", "Meera Nair"
PAPERS = ["Identity proof", "Address proof", "Education certificates"]


@pytest.fixture
def step(files, session, task, monkeypatch):  # noqa: F811
    """Sneha's joining papers, not started, with file storage switched on."""
    monkeypatch.setattr(Settings, "can_store_files", property(lambda self: True))
    found = task(JOINER, "joining_documentation")
    assert found.definition.documents == PAPERS
    found.status, found.completed_at, found.completed_by = TaskStatus.NOT_STARTED, None, None
    found.submitted_at = None
    found.assignment.papers_notice_at = datetime.now(UTC)
    session.commit()
    return found


def upload(person, step, name="", file="Card.pdf", content=PDF, key=None):
    headers = {
        "Idempotency-Key": key or uuid.uuid4().hex,
        "X-File-Name": quote(file),
        "X-Document-Name": quote(name),
    }
    return person.post(f"/api/me/tasks/{step.id}/files", content=content, headers=headers)


def seen(browser, who, step):
    path = {
        JOINER: "/me/journey",
        MANAGER: f"/manager/joiners/{step.assignment_id}",
        HR: f"/hr/joiners/{step.assignment_id}",
    }[who]
    return next(t for t in browser(who).data(path)["tasks"] if t["id"] == str(step.id))


def submit(person, step, body=None):
    return person.change(f"/tasks/{step.id}/submit", body or {})


def test_papers_go_to_hr_and_nobody_else(browser, session, step):
    joiner = browser(JOINER)
    assert seen(browser, JOINER, step)["can_add_files"]
    for name in PAPERS[:2]:
        assert upload(joiner, step, name).status_code == 200
    refused = submit(joiner, step)
    assert refused.status_code == 422
    assert (
        refused.json()["error"]["message"] == "Please upload these first: Education certificates."
    )
    assert upload(joiner, step, PAPERS[2], file="मार्कशीट.pdf").status_code == 200

    mine = seen(browser, JOINER, step)
    assert mine["status"] == "in_progress"
    assert [d["name"] for d in mine["documents"]] == PAPERS
    path = f"/api/files/{mine['documents'][0]['id']}"
    # Not sent yet, so HR cannot look.
    assert seen(browser, HR, step)["documents"] == []
    assert browser(HR).get(path).status_code == 404

    assert submit(joiner, step).status_code == 200
    need = [n for n in browser(HR).data("/hr/today")["needs"] if n["joiner_name"] == JOINER]
    assert any(n["detail"].startswith("Sent for you to check") for n in need)
    assert len(seen(browser, HR, step)["documents"]) == 3
    opened = browser(HR).get(path)
    assert (opened.status_code, opened.content) == (200, PDF)
    assert opened.headers["content-disposition"].startswith("attachment")
    assert opened.headers["cache-control"] == "no-store"
    log = session.scalars(select(AuditLog).where(AuditLog.entity_id == step.id)).all()
    assert [a.action for a in log].count("open_file") == 1
    assert "Card" not in str([(a.before, a.after) for a in log])

    # The manager sees how it is going, but not the papers.
    assert seen(browser, MANAGER, step)["status"] == "submitted"
    assert seen(browser, MANAGER, step)["documents"] == []
    for who in (MANAGER, BUDDY, "Rahul Verma", "Priya Nair"):
        assert browser(who).get(path).status_code == 404
    assert browser().get(path).status_code == 401
    assert joiner.get(path).content == PDF
    assert browser(HR).change(f"/tasks/{step.id}/approve").status_code == 200


def test_a_paper_can_be_replaced_until_it_is_sent_and_after_hr_asks(browser, step, files):  # noqa: F811
    kept, _ = files
    joiner = browser(JOINER)
    for name in PAPERS:
        upload(joiner, step, name)
    first = seen(browser, JOINER, step)["documents"][0]["id"]
    assert browser(HR).send_change("DELETE", f"/me/files/{first}").status_code == 404
    assert joiner.send_change("DELETE", f"/me/files/{first}").status_code == 200
    assert len(kept) == 2
    assert upload(joiner, step, PAPERS[0]).status_code == 200
    assert submit(joiner, step).status_code == 200
    second = seen(browser, JOINER, step)["documents"][0]["id"]
    assert joiner.send_change("DELETE", f"/me/files/{second}").status_code == 409
    assert upload(joiner, step, PAPERS[0]).status_code == 403

    asked = browser(HR).change(f"/tasks/{step.id}/request_changes", {"text": "Not clear"})
    assert asked.status_code == 200
    assert joiner.send_change("DELETE", f"/me/files/{second}").status_code == 200
    assert upload(joiner, step, PAPERS[0]).status_code == 200


def test_only_the_joiner_uploads_and_only_real_papers(browser, session, step, files):  # noqa: F811
    kept, state = files
    for who in (HR, MANAGER, BUDDY, "Priya Nair"):
        assert upload(browser(who), step, PAPERS[0]).status_code == 403
    joiner = browser(JOINER)
    assert upload(joiner, step, "Bank password").status_code == 422
    assert upload(joiner, step, PAPERS[0], content=b"MZ program").status_code == 422
    assert upload(joiner, step, PAPERS[0], file="run.exe").status_code == 422
    assert upload(joiner, step, PAPERS[0], content=b"").status_code == 422
    assert kept == {}
    state["fail"] = 503
    assert upload(joiner, step, PAPERS[0]).status_code == 503
    assert session.scalars(select(JoinerDocument)).all() == []
    state["fail"] = 0
    # A double click saves one.
    for _ in range(2):
        assert upload(joiner, step, PAPERS[0], key="same-key-123").status_code == 200
    assert len(kept) == len(seen(browser, JOINER, step)["documents"]) == 1


def test_work_for_a_review_can_have_files_too(browser, session, step, task):
    work = task(JOINER, "role_shadowing")
    assert upload(browser(JOINER), work, file="Notes.pdf").status_code == 200
    # Nothing was asked for by name, so words are still needed.
    assert submit(browser(JOINER), work).status_code == 422
    assert submit(browser(JOINER), work, {"text": "My notes are in the file."}).status_code == 200
    (item,) = seen(browser, MANAGER, work)["documents"]
    assert item["name"] is None
    assert browser(MANAGER).get(f"/api/files/{item['id']}").content == PDF
    simple = task(JOINER, "business_overview")
    assert upload(browser(JOINER), simple).status_code == 403


def test_without_file_storage_the_step_is_not_a_dead_end(browser, session, task):
    found = task(JOINER, "joining_documentation")
    found.status, found.completed_at = TaskStatus.IN_PROGRESS, None
    session.commit()
    assert not seen(browser, JOINER, found)["can_add_files"]
    assert submit(browser(JOINER), found).status_code == 422
    words = {"text": "I gave the papers to HR in person."}
    assert submit(browser(JOINER), found, words).status_code == 200
    assert seen(browser, HR, found)["submission"]["note"] == words["text"]
