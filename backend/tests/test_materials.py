"""What a plan gives the joiner is decided once, in the plan. The right person is then asked."""

import uuid
from datetime import timedelta
from urllib.parse import quote

import pytest

from app.models.enums import TaskStatus
from tests.test_sharing import PDF, files  # noqa: F401

HR, MANAGER, JOINER, OTHER = "Meera Nair", "Vikram Singh", "Kabir Malhotra", "Rahul Verma"
KEY = "/hr/templates/software_engineer"
STEP = {
    "title": "Set up your project",
    "summary": "Get the project running.",
    "due_day": 12,
    "responsible": "joiner",
    "accountable": "manager",
}
WIKI = "https://example.com/wiki"


@pytest.fixture
def step(session, task, settings):
    """A step of a running plan that gives the joiner these things."""

    def with_materials(*materials, days=2, **changes):
        found = task(JOINER, "role_shadowing")
        found.definition.materials = list(materials)
        found.due_date = settings.today() + timedelta(days=days)
        found.link_requested_at, found.shared = None, []
        found.status, found.completed_at = TaskStatus.NOT_STARTED, None
        for name, value in changes.items():
            setattr(found.definition, name, value)
        session.commit()
        return found

    return with_materials


LETTER = {"title": "Appointment letter", "given_by": "hr"}
REPO = {"title": "Code repository", "given_by": "manager"}
BOARD = {"title": "Task board", "given_by": "manager"}


def _mine(browser, step):
    tasks = browser(JOINER).data("/me/journey")["tasks"]
    return next(t for t in tasks if t["id"] == str(step.id))


def _hr_needs(browser):
    needs = browser(HR).data("/hr/today")["needs"]
    return [n for n in needs if n["kind"] == "attach"]


def _manager_needs(browser):
    actions = browser(MANAGER).data("/manager/actions")
    return [a["missing"] for a in actions if a["kind"] == "link"]


def _give(person, step, title, url=WIKI):
    return person.change(f"/tasks/{step.id}/materials/link", {"title": title, "url": url})


def _send(person, path, title=None, key="material-file-1", content=PDF):
    headers = {"Idempotency-Key": key, "X-File-Name": "Letter.pdf"}
    if title:
        headers["X-Document-Name"] = quote(title)
    return person.post(f"/api{path}", content=content, headers=headers)


@pytest.mark.parametrize(("days", "asked"), [(4, False), (3, True), (-2, True)])
def test_hr_is_asked_for_what_the_plan_says_hr_gives(browser, step, days, asked):
    step(LETTER, days=days)
    needs = _hr_needs(browser)
    assert bool(needs) is asked
    assert _manager_needs(browser) == []
    if asked:
        assert needs[0]["title"] == "Attach for them: Appointment letter"
        assert needs[0]["urgent"] is (days < 0)
    # The To do page has it too, even while the step itself waits on the joiner.
    work = browser(HR).data("/hr/work?for_hr=true&limit=100")
    found = [w["asked_of_hr"] for w in work if w["asked_of_hr"]]
    assert ("Attach for them: Appointment letter" in found) is asked


def test_the_delay_counts_against_whoever_has_to_give_it(browser, step):
    found = step(LETTER, days=-2)
    assert _mine(browser, found)["waiting_on"] == "hr"
    assert _give(browser(HR), found, "Appointment letter").status_code == 200
    after = _mine(browser, found)
    assert (after["waiting_on"], after["materials"][0]["given"]) == ("joiner", True)
    assert _hr_needs(browser) == []


def test_hr_and_the_manager_are_both_asked_for_their_own_part(browser, step):
    found = step(REPO, LETTER, BOARD)
    assert _hr_needs(browser)[0]["title"] == "Attach for them: Appointment letter"
    assert _manager_needs(browser) == [["Code repository", "Task board"]]
    assert _give(browser(MANAGER), found, "Code repository").status_code == 200
    # One of two things is not enough, and HR is still asked for theirs.
    assert _manager_needs(browser) == [["Task board"]]
    assert _give(browser(MANAGER), found, "Task board").status_code == 200
    assert _manager_needs(browser) == []
    assert len(_hr_needs(browser)) == 1
    assert _mine(browser, found)["waiting_on"] == "hr"


def test_nobody_is_asked_when_it_is_the_same_for_everyone(browser, step):
    found = step({"title": "Company wiki", "given_by": "company", "url": WIKI}, days=0)
    assert (_hr_needs(browser), _manager_needs(browser)) == ([], [])
    mine = _mine(browser, found)
    assert (mine["materials"][0]["url"], mine["waiting_on"]) == (WIKI, "joiner")


def test_only_the_person_the_plan_names_can_give_it(browser, step):
    found = step(LETTER, REPO)
    for name in (MANAGER, OTHER, JOINER, "Priya Nair"):
        assert _give(browser(name), found, "Appointment letter").status_code == 403, name
    for name in (HR, OTHER, JOINER):
        assert _give(browser(name), found, "Code repository").status_code == 403, name
    assert _give(browser(HR), found, "Something else").status_code == 403
    assert _give(browser(HR), found, "Appointment letter", "javascript:x").status_code == 422
    assert _mine(browser, found)["shared"] == []


def test_what_hr_gives_is_between_hr_and_the_joiner(browser, step, files):  # noqa: F811
    kept, _ = files
    found = step(LETTER)
    path = f"/tasks/{found.id}/materials/file"
    assert _send(browser(MANAGER), path, "Appointment letter").status_code == 403
    sent = _send(browser(HR), path, "Appointment letter")
    assert sent.status_code == 200, sent.text
    item = sent.json()["data"]["id"]
    for name, status in ((JOINER, 200), (HR, 200), (MANAGER, 404), (OTHER, 404)):
        assert browser(name).get(f"/api/shared/{item}/file").status_code == status, name
    joiner_id = found.assignment_id
    assert browser(MANAGER).data(f"/manager/joiners/{joiner_id}")["shared"] == []
    removing = f"/manager/joiners/{joiner_id}/shared/{item}"
    assert browser(MANAGER).send_change("DELETE", removing).status_code == 404
    # A wrong file can be taken back, and then it is asked for again.
    assert browser(MANAGER).send_change("DELETE", f"/materials/{item}").status_code == 404
    assert browser(HR).send_change("DELETE", f"/materials/{item}").status_code == 200
    assert kept == {}
    assert len(_hr_needs(browser)) == 1


def test_a_step_that_gives_something_is_not_done_without_it(browser, step):
    found = step(LETTER, responsible="hr", accountable="hr", requires_review=False)
    assert browser(HR).change(f"/tasks/{found.id}/start").status_code == 200
    done = browser(HR).change(f"/tasks/{found.id}/complete")
    assert done.status_code == 422
    assert "Appointment letter" in done.json()["error"]["message"]
    assert _give(browser(HR), found, "Appointment letter").status_code == 200
    assert browser(HR).change(f"/tasks/{found.id}/complete").status_code == 200


def test_the_buddy_does_not_see_it(browser, step, assignment):
    found = step(LETTER, {"title": "Wiki", "given_by": "company", "url": WIKI}, responsible="buddy")
    buddy = browser(assignment(JOINER).buddy.full_name)
    text = buddy.get("/api/mentoring").text
    assert found.definition.title in text
    assert "Appointment letter" not in text and WIKI not in text


def _saved(hr, title=STEP["title"]):
    return next(t for t in hr.data(KEY)["tasks"] if t["title"] == title)


@pytest.mark.parametrize(
    "materials",
    [
        [{"title": "Wiki", "given_by": "company"}],
        [{"title": "Wiki", "given_by": "company", "url": "javascript:x"}],
        [{"title": "Wiki", "given_by": "company", "url": WIKI, "file_id": str(uuid.uuid4())}],
        [{"title": "Wiki", "given_by": "company", "file_id": str(uuid.uuid4())}],
        [REPO | {"url": WIKI}],
        [REPO, REPO | {"title": "code repository"}],
        [REPO | {"given_by": "buddy"}],
        [REPO | {"title": f"Thing {n}"} for n in range(11)],
    ],
)
def test_a_plan_only_takes_what_can_really_be_given(browser, materials):
    path = f"{KEY}/tasks"
    assert browser(HR).change(path, STEP | {"materials": materials}).status_code == 422


def test_a_file_added_once_reaches_every_new_joiner(browser, session, files, task):  # noqa: F811
    hr = browser(HR)
    sent = _send(hr, f"{KEY}/files")
    assert sent.status_code == 200, sent.text
    file_id = sent.json()["data"]["id"]
    guide = {"title": "Set-up guide", "given_by": "company", "file_id": file_id}
    # The name and size come from the server, whatever is sent.
    body = STEP | {"materials": [guide | {"file_name": "other.exe", "size_bytes": 1}, REPO]}
    assert hr.change(f"{KEY}/tasks", body).status_code == 200
    saved = _saved(hr)
    assert saved["materials"][0]["file_name"] == "Letter.pdf"
    assert saved["materials"][0]["size_bytes"] == len(PDF)

    # Changing the step keeps the file.
    assert hr.change(f"{KEY}/tasks/{saved['id']}", body | {"due_day": 14}).status_code == 200
    path = f"/api/template-files/{file_id}"
    assert hr.get(path).content == PDF
    # Nobody has this step yet, so no joiner or manager can open it.
    assert browser(JOINER).get(path).status_code == 404
    running = task(JOINER, "role_shadowing")
    running.definition.materials = saved["materials"][:1]
    session.commit()
    for name, status in ((JOINER, 200), (MANAGER, 200), (OTHER, 404), ("Priya Nair", 404)):
        assert browser(name).get(path).status_code == status, name


def test_a_file_from_another_plan_cannot_be_borrowed(browser, files):  # noqa: F811
    hr = browser(HR)
    file_id = _send(hr, f"{KEY}/files").json()["data"]["id"]
    body = STEP | {"materials": [{"title": "Guide", "given_by": "company", "file_id": file_id}]}
    assert hr.change("/hr/templates/product_associate/tasks", body).status_code == 422


def test_only_whoever_may_change_the_plan_adds_files(browser, files):  # noqa: F811
    kept, state = files
    for name in (MANAGER, JOINER):
        home = "/manager/templates/software_engineer" if name == MANAGER else KEY
        assert _send(browser(name), f"{home}/files").status_code in {403, 404, 409}, name
    assert _send(browser(HR), f"{KEY}/files", content=b"MZ not a pdf").status_code == 422
    assert kept == {}
    state["fail"] = 500
    assert _send(browser(HR), f"{KEY}/files").status_code == 503
