"""Files and links from the manager: who may share, who may open, and what storage gets."""

import io
import zipfile
from urllib.parse import quote

import httpx
import pytest
from sqlalchemy import delete, select

from app.api.sharing import get_storage
from app.models import AuditLog, RateLimit, SharedItem
from app.models.enums import TaskStatus
from app.services.shared import MAX_ITEMS
from app.storage.client import Storage

PDF = b"%PDF-1.7 a short guide"
PNG = b"\x89PNG\r\n\x1a\n rest"
MANAGER, JOINER, BUDDY = "Vikram Singh", "Kabir Malhotra", "Karan Joshi"


def office(folder, *, extra=()):
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as parts:
        for name in ("[Content_Types].xml", f"{folder}/main.xml", *extra):
            parts.writestr(name, "x")
    return file.getvalue()


@pytest.fixture
def files(browser, settings, engine):
    """A pretend storage service. `kept` holds the files; `fail` makes it answer with an error."""
    with engine.begin() as connection:
        connection.execute(delete(RateLimit))
    kept: dict[str, bytes] = {}
    state = {"fail": 0, "calls": []}

    def answer(request: httpx.Request) -> httpx.Response:
        state["calls"].append(request)
        if state["fail"]:
            return httpx.Response(state["fail"])
        path = request.url.path
        if request.method == "PUT":
            kept[path] = request.content
        elif request.method == "DELETE":
            kept.pop(path, None)
        elif path not in kept:
            return httpx.Response(404)
        return httpx.Response(200, content=kept.get(path, b""))

    config = type(settings)(
        **(
            settings.model_dump()
            | {
                "storage_endpoint": "https://s3.test-1.example.com",
                "storage_bucket": "test-bucket",
                "storage_key_id": "key-id",
                "storage_secret_key": "storage-secret",
            }
        )
    )
    http = httpx.Client(transport=httpx.MockTransport(answer))
    browser().app.dependency_overrides[get_storage] = lambda: Storage(http, config)
    return kept, state


def send(person, joiner, content=PDF, name="Guide.pdf", key="upload-key-1", **more):
    headers = {"Idempotency-Key": key, "X-File-Name": quote(name)}
    if "title" in more:
        headers["X-File-Title"] = quote(more["title"])
    params = {"task_id": str(more["task_id"])} if "task_id" in more else None
    path = f"/api/manager/joiners/{joiner.id}/files"
    return person.post(path, content=content, headers=headers, params=params)


def given(person):
    return person.data("/me/shared")


def test_a_file_reaches_the_joiner_and_opens_unchanged(browser, assignment, files):
    kept, state = files
    joiner = assignment(JOINER)
    sent = send(browser(MANAGER), joiner, name="Team हैंडबुक.pdf", title="Team handbook")
    assert sent.status_code == 200, sent.text
    assert list(kept.values()) == [PDF]
    upload = state["calls"][0]
    assert upload.headers["authorization"].startswith("AWS4-HMAC-SHA256 Credential=key-id/")
    assert "storage-secret" not in str(upload.headers)

    person = browser(JOINER)
    (item,) = given(person)
    assert (item["title"], item["file_name"], item["size_bytes"], item["task_id"]) == (
        "Team handbook",
        "Team हैंडबुक.pdf",
        len(PDF),
        None,
    )
    assert "storage_key" not in item
    opened = person.get(f"/api/shared/{item['id']}/file")
    assert (opened.status_code, opened.content) == (200, PDF)
    assert opened.headers["content-type"] == "application/pdf"
    assert opened.headers["content-disposition"].startswith("attachment;")
    assert opened.headers["x-content-type-options"] == "nosniff"


def test_only_the_joiner_their_manager_and_hr_can_open_it(browser, assignment, files):
    item = send(browser(MANAGER), assignment(JOINER)).json()["data"]["id"]
    path = f"/api/shared/{item}/file"
    buddy = assignment(JOINER).buddy.full_name
    for name in (JOINER, MANAGER, "Meera Nair"):
        assert browser(name).get(path).status_code == 200, name
    for name in (buddy, "Rahul Verma", "Priya Nair"):
        assert browser(name).get(path).status_code == 404, name
    assert browser().get(path).status_code == 401


def test_only_their_own_manager_can_share(browser, assignment, files):
    kept, _ = files
    joiner = assignment(JOINER)
    links = {"links": [{"url": "https://example.com/a"}]}
    for name in ("Rahul Verma", "Meera Nair", JOINER, "Priya Nair"):
        assert send(browser(name), joiner).status_code == 403, name
        path = f"/manager/joiners/{joiner.id}/links"
        assert browser(name).change(path, links).status_code == 403, name
    assert send(browser(), joiner).status_code == 401
    assert kept == {}


def test_several_links_are_saved_together_or_not_at_all(browser, assignment, files):
    manager, joiner = browser(MANAGER), assignment(JOINER)
    path = f"/manager/joiners/{joiner.id}/links"
    good = [{"url": "https://example.com/a", "title": "Handbook"}, {"url": "https://b.example/x"}]
    assert manager.change(path, {"links": [*good, {"url": "javascript:x"}]}).status_code == 422
    assert given(browser(JOINER)) == []
    assert manager.change(path, {"links": good}).status_code == 200
    titles = {i["title"] for i in given(browser(JOINER))}
    assert titles == {"Handbook", "Link on b.example"}
    assert manager.change(path, {"links": []}).status_code == 422


def test_a_file_answers_a_step_that_waits_for_a_link(browser, session, task, files):
    step = task(JOINER, "role_shadowing")
    step.shared, step.status, step.completed_at = [], TaskStatus.NOT_STARTED, None
    session.commit()
    joiner, manager = browser(JOINER), browser(MANAGER)

    def mine():
        return next(t for t in joiner.data("/me/journey")["tasks"] if t["id"] == str(step.id))

    if not mine()["link_requested"]:
        assert joiner.change(f"/tasks/{step.id}/request_link").status_code == 200
    assert mine()["waiting_on"] == "manager"
    sent = send(manager, step.assignment, task_id=step.id)
    assert sent.status_code == 200, sent.text
    assert (mine()["waiting_on"], len(mine()["shared"])) == ("joiner", 1)
    assert given(joiner)[0]["task_title"] == step.definition.title

    # Taking it back means the step waits on the manager again.
    path = f"/manager/joiners/{step.assignment_id}/shared/{sent.json()['data']['id']}"
    assert manager.send_change("DELETE", path).status_code == 200
    assert (mine()["waiting_on"], given(joiner)) == ("manager", [])


def test_a_buddy_never_sees_what_was_shared(browser, session, assignment, files):
    joiner = assignment(JOINER)
    for step in joiner.tasks:
        step.status, step.completed_at = TaskStatus.NOT_STARTED, None
    session.commit()
    open_step = next(t for t in joiner.tasks if t.definition.is_dynamic_slot)
    assert send(browser(MANAGER), joiner, task_id=open_step.id).status_code == 200
    buddy = browser(joiner.buddy.full_name)
    assert "Guide.pdf" not in buddy.get("/api/mentoring").text


@pytest.mark.parametrize("key", ["posh_pii_training", "survey_30", "kra_alignment"])
def test_steps_that_take_nothing(browser, task, files, key):
    step = task(JOINER, key)
    assert send(browser(MANAGER), step.assignment, task_id=step.id).status_code == 403


def test_a_step_of_someone_else_is_refused(browser, assignment, task, files):
    other = task("Priya Nair", "role_shadowing")
    assert send(browser(MANAGER), assignment(JOINER), task_id=other.id).status_code == 403


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("page.html", b"<script>alert(1)</script>"),
        ("page.pdf", b"<script>alert(1)</script>"),
        ("run.exe", b"MZ"),
        ("old.doc", b"\xd0\xcf\x11\xe0"),
        ("macro.docx", office("word", extra=["word/vbaProject.bin"])),
        ("sheet.docx", office("xl")),
        ("broken.xlsx", b"PK\x03\x04 broken"),
        ("noending", PDF),
        ("empty.pdf", b""),
    ],
)
def test_other_kinds_of_file_are_refused(browser, assignment, files, name, content):
    kept, _ = files
    assert send(browser(MANAGER), assignment(JOINER), content, name).status_code == 422
    assert kept == {}


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("a.docx", office("word")),
        ("b.PPTX", office("ppt")),
        ("c.xlsx", office("xl")),
        ("d.png", PNG),
        ("../../e.pdf", PDF),
    ],
)
def test_allowed_kinds(browser, assignment, files, name, content):
    assert send(browser(MANAGER), assignment(JOINER), content, name).status_code == 200
    assert given(browser(JOINER))[0]["file_name"] == name.rpartition("/")[2]


def test_a_file_over_the_limit_is_refused_before_it_is_read(browser, assignment, files):
    big = PDF + b"0" * (10 * 1024 * 1024)
    assert send(browser(MANAGER), assignment(JOINER), big).status_code == 413
    # Everything else keeps its small limit.
    path = f"/api/manager/joiners/{assignment(JOINER).id}/links"
    assert browser(MANAGER).post(path, content=b"0" * 70_000).status_code == 413


def test_a_retry_does_not_make_a_second_copy(browser, assignment, files):
    kept, _ = files
    manager, joiner = browser(MANAGER), assignment(JOINER)
    first, second = send(manager, joiner), send(manager, joiner)
    assert first.json()["data"] == second.json()["data"]
    assert (len(kept), len(given(browser(JOINER)))) == (1, 1)
    # The same key for another file is a mistake, and leaves nothing behind.
    assert send(manager, joiner, PNG, "x.png").status_code == 409
    assert list(kept.values()) == [PDF]


@pytest.mark.parametrize("status", [500, 403, 429])
def test_storage_trouble_is_explained_and_saves_nothing(
    browser, session, assignment, files, status
):
    _, state = files
    state["fail"] = status
    failed = send(browser(MANAGER), assignment(JOINER))
    assert failed.status_code == 503
    assert "Try again" in failed.json()["error"]["message"]
    assert session.scalars(select(SharedItem).where(SharedItem.kind == "file")).all() == []


def test_without_storage_links_still_work(browser, assignment):
    manager, joiner = browser(MANAGER), assignment(JOINER)
    refused = send(manager, joiner)
    assert (refused.status_code, "link instead" in refused.text) == (503, True)
    assert manager.data(f"/manager/joiners/{joiner.id}")["can_share_files"] is False
    links = {"links": [{"url": "https://example.com/a"}]}
    assert manager.change(f"/manager/joiners/{joiner.id}/links", links).status_code == 200


def test_removing_deletes_the_file_and_is_recorded(browser, session, assignment, files):
    kept, _ = files
    manager, joiner = browser(MANAGER), assignment(JOINER)
    item = send(manager, joiner, title="Private words").json()["data"]["id"]
    path = f"/manager/joiners/{joiner.id}/shared/{item}"
    assert browser("Rahul Verma").send_change("DELETE", path).status_code == 403
    assert manager.send_change("DELETE", path).status_code == 200
    assert (kept, given(browser(JOINER))) == ({}, [])
    assert manager.send_change("DELETE", path).status_code == 404
    log = session.scalars(
        select(AuditLog).where(AuditLog.entity_id == joiner.id, AuditLog.actor_role == "manager")
    ).all()
    assert [entry.action for entry in log] == ["share_file", "remove_shared"]
    assert "Private words" not in str([(e.before, e.after) for e in log])


def test_hr_and_the_manager_see_the_same_list(browser, assignment, files):
    manager, joiner = browser(MANAGER), assignment(JOINER)
    send(manager, joiner)
    seen = manager.data(f"/manager/joiners/{joiner.id}")["shared"]
    assert seen[0]["file_name"] == "Guide.pdf"
    assert browser("Meera Nair").data(f"/hr/joiners/{joiner.id}")["shared"] == seen


def test_there_is_a_limit_for_each_joiner(browser, assignment, files):
    manager, joiner = browser(MANAGER), assignment(JOINER)
    path = f"/manager/joiners/{joiner.id}/links"
    ten = {"links": [{"url": f"https://example.com/{n}"} for n in range(10)]}
    room = MAX_ITEMS - len(given(browser(JOINER)))
    for _ in range(room // 10):
        assert manager.change(path, ten).status_code == 200
    assert manager.change(path, ten).status_code == 409


def test_the_joiner_sees_who_is_there_for_them(browser):
    journey = browser(JOINER).data("/me/journey")
    assert journey["manager"]["full_name"] == MANAGER
    assert journey["buddy"]["full_name"]
