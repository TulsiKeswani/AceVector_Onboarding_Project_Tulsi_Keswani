"""Documents for every role: HR adds one once, and every joiner has it."""

import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

import pytest
from sqlalchemy import select

from app.models import AuditLog, CompanyDocument
from app.services import company_documents
from tests.test_sharing import PDF, files  # noqa: F401

HR, MANAGER, JOINER, BUDDY = "Meera Nair", "Vikram Singh", "Kabir Malhotra", "Divya Rao"
JOINERS = (JOINER, "Aarav Mehta", "Priya Nair", "Rohan Gupta", "Sneha Iyer")
HOME = "/hr/company-documents"
WIKI = "https://example.com/policies"
POSH = "posh_pii_training"


def _link(person, title="Code of Conduct", step=None, url=WIKI):
    return person.change(f"{HOME}/link", {"title": title, "url": url, "step_key": step})


def _file(person, path=f"{HOME}/file", *, title="POSH policy", content=PDF, step=None, **more):
    headers = {
        "Idempotency-Key": more.get("key", "company-file-1"),
        "X-File-Name": quote(more.get("name", "Policy.pdf")),
        "X-Document-Name": quote(title),
    }
    params = {"step_key": step} if step else None
    return person.post(f"/api{path}", content=content, headers=headers, params=params)


def _of(browser, name=JOINER):
    return {d["title"]: d for d in browser(name).data("/company-documents")}


def _id(saved):
    assert saved.status_code == 200, saved.text
    return saved.json()["data"]["id"]


def test_one_document_reaches_the_joiners_of_every_role(browser):
    _id(_link(browser(HR), step=POSH))
    tasks = set()
    for name in JOINERS:
        found = _of(browser, name)["Code of Conduct"]
        assert (found["url"], found["step_title"]) == (WIKI, "POSH & PII Training"), name
        tasks.add(found["task_id"])
    # Each on the step of their own plan.
    assert len(tasks) == len(JOINERS)
    mine = {t["id"]: t["title"] for t in browser(JOINER).data("/me/journey")["tasks"]}
    assert mine[_of(browser)["Code of Conduct"]["task_id"]] == "POSH & PII Training"


def test_a_running_plan_only_gets_it_under_resources(browser, session, assignment):
    _id(_link(browser(HR), step=POSH))
    joiner = assignment(JOINER)
    joiner.created_at = datetime.now(UTC) - timedelta(days=1)
    session.commit()
    found = _of(browser)["Code of Conduct"]
    assert (found["task_id"], found["step_title"]) == (None, "POSH & PII Training")


def test_a_document_does_not_need_a_step(browser):
    _id(_link(browser(HR)))
    found = _of(browser)["Code of Conduct"]
    assert (found["task_id"], found["step_title"]) == (None, None)


def test_the_steps_to_choose_from_are_the_ones_every_joiner_gets(browser):
    keys = {s["key"] for s in browser(HR).data(HOME)["steps"]}
    assert {"joining_documentation", "business_orientation", "support_directory", POSH} <= keys
    assert not keys & {"job_training", "role_shadowing", "survey_30", "survey_90"}
    for step in ("job_training", "survey_30", "made_up"):
        assert _link(browser(HR), step=step).status_code == 422


def test_a_file_is_added_opened_replaced_and_removed(browser, files):  # noqa: F811
    kept, _ = files
    hr = browser(HR)
    document = _id(_file(hr, step=POSH))
    assert list(kept.values()) == [PDF]
    path = f"/company-documents/{document}/file"
    for name in (JOINER, MANAGER, BUDDY, HR):
        opened = browser(name).get(f"/api{path}")
        assert (opened.status_code, opened.content) == (200, PDF), name
        assert opened.headers["content-disposition"].startswith("attachment")

    newer = b"%PDF-1.7 the next version"
    replaced = _file(browser(HR), f"{HOME}/{document}/file", content=newer, key="company-file-2")
    assert _id(replaced) == document
    # Everyone has the new version, and the old file is gone.
    assert list(kept.values()) == [newer]
    assert browser("Aarav Mehta").get(f"/api{path}").content == newer

    link = browser(HR).change(f"{HOME}/{document}/link", {"url": WIKI})
    assert (link.status_code, kept) == (200, {})
    assert _of(browser)["POSH policy"]["url"] == WIKI
    assert browser(JOINER).get(f"/api{path}").status_code == 404

    assert browser(HR).send_change("DELETE", f"{HOME}/{document}").status_code == 200
    assert _of(browser) == {}
    assert browser(HR).send_change("DELETE", f"{HOME}/{document}").status_code == 404


def test_removing_a_file_takes_it_out_of_storage(browser, files):  # noqa: F811
    kept, _ = files
    document = _id(_file(browser(HR)))
    assert browser(HR).send_change("DELETE", f"{HOME}/{document}").status_code == 200
    assert kept == {}


def test_the_same_request_twice_adds_one_document(browser, files, session):  # noqa: F811
    first, again = _file(browser(HR)), _file(browser(HR))
    assert _id(first) == _id(again)
    assert len(session.scalars(select(CompanyDocument)).all()) == len(files[0]) == 1


def test_only_hr_can_change_them(browser, files):  # noqa: F811
    document = _id(_link(browser(HR)))
    for name in (MANAGER, JOINER, BUDDY):
        person = browser(name)
        assert person.get(f"/api{HOME}").status_code == 403, name
        assert _link(person, "Another").status_code == 403, name
        assert _file(person).status_code == 403, name
        assert _file(person, f"{HOME}/{document}/file").status_code == 403, name
        assert person.change(f"{HOME}/{document}/link", {"url": WIKI}).status_code == 403, name
        assert person.send_change("DELETE", f"{HOME}/{document}").status_code == 403, name
    assert files[0] == {}
    visitor = browser()
    assert visitor.get("/api/company-documents").status_code == 401
    assert visitor.get(f"/api/company-documents/{document}/file").status_code == 401


def test_a_second_document_with_the_same_name_is_refused(browser, files):  # noqa: F811
    _id(_link(browser(HR)))
    again = _link(browser(HR), "code of conduct")
    assert again.status_code == 409
    assert "Replace that one" in again.json()["error"]["message"]
    assert _file(browser(HR), title="CODE of conduct").status_code == 409
    assert files[0] == {}


@pytest.mark.parametrize(
    "bad",
    [
        {"title": " "},
        {"title": "x" * 101},
        {"url": "javascript:alert(1)"},
        {"url": "not a link"},
        {"url": ""},
    ],
)
def test_a_bad_link_is_refused(browser, bad):
    assert _link(browser(HR), **({"title": "Policy"} | bad)).status_code == 422


def test_a_bad_file_is_refused(browser, files):  # noqa: F811
    hr = browser(HR)
    assert _file(hr, content=b"<html>", name="Policy.pdf").status_code == 422
    assert _file(hr, content=b"MZ", name="Policy.exe").status_code == 422
    assert _file(hr, content=b"").status_code == 422
    assert _file(hr, title="x").status_code == 422
    assert _file(hr, f"{HOME}/{uuid.uuid4()}/file").status_code == 404
    assert files[0] == {}


def test_nothing_is_saved_when_storage_fails(browser, files, session):  # noqa: F811
    document = _id(_file(browser(HR)))
    files[1]["fail"] = 500
    assert _file(browser(HR), title="Leave policy", key="company-file-2").status_code >= 500
    assert _file(browser(HR), f"{HOME}/{document}/file", key="company-file-3").status_code >= 500
    files[1]["fail"] = 0
    assert list(_of(browser)) == ["POSH policy"]
    assert browser(JOINER).get(f"/api/company-documents/{document}/file").content == PDF


def test_there_is_a_limit(browser, monkeypatch):
    monkeypatch.setattr(company_documents, "MAX_DOCUMENTS", 1)
    _id(_link(browser(HR)))
    assert _link(browser(HR), "Leave policy").status_code == 409


def test_every_change_is_recorded(browser, session):
    document = _id(_link(browser(HR)))
    browser(HR).change(f"{HOME}/{document}/link", {"url": f"{WIKI}/2"})
    browser(HR).send_change("DELETE", f"{HOME}/{document}")
    entries = session.scalars(select(AuditLog).where(AuditLog.entity_type == "company_document"))
    found = list(entries)
    assert sorted(e.action for e in found) == ["add", "remove", "replace"]
    assert "example.com" not in str([(e.before, e.after) for e in found])
