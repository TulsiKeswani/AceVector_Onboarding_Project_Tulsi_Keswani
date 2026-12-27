"""A plan for a new role: HR or one chosen manager drafts it, and only HR publishes it."""

import json

import httpx
import pytest
from sqlalchemy import select

from app.models import AuditLog

STEP = {
    "title": "Read a sales report",
    "summary": "Learn what the numbers mean.",
    "steps": ["Open last month's report.", "Write down two questions."],
    "due_day": 12,
    "responsible": "joiner",
    "accountable": "manager",
}
KEY = "/hr/templates/data_analyst"
MINE = "/manager/templates/data_analyst"


@pytest.fixture
def hr(browser):
    return browser("Meera Nair")


@pytest.fixture
def pick(hr):
    options = hr.data("/hr/options")
    return lambda kind, name: next(o["id"] for o in options[kind] if o["name"] == name)


@pytest.fixture
def draft(hr, pick):
    def make(manager=None, **changes):
        body = {
            "designation": "Data Analyst",
            "department_id": pick("departments", "Technology"),
            "brief": "Builds sales reports for the marketplace team",
        }
        if manager:
            give = {"manager_id": pick("managers", manager), "note": "You know this work best."}
            body["hand_over"] = give
        return hr.change("/hr/templates", body | changes)

    return make


def _status(person, path=KEY):
    return person.data(path)["status"]


def _joiner(hr, pick, settings, template="data_analyst"):
    return hr.change(
        "/hr/joiners",
        {
            "full_name": "Arnav Pillai",
            "email": "arnav@example.com",
            "department_id": pick("departments", "Technology"),
            "template_key": template,
            "manager_id": pick("managers", "Rahul Verma"),
            "joining_date": settings.today().isoformat(),
            "send_invite": False,
        },
    )


def test_a_draft_starts_with_what_every_joiner_gets(hr, draft):
    assert draft().status_code == 200
    made = hr.data(KEY)
    assert (made["status"], made["joiners"], made["role_steps"]) == ("draft", 0, 0)
    assert made["department_name"] == "Technology"
    titles = {t["title"] for t in made["tasks"]}
    assert {"POSH & PII Training", "30-Day Experience Survey"} <= titles
    assert not {"Technical Training", "Shadow a Code Review"} & titles
    checks = [t["survey_checkpoint"] for t in made["tasks"] if t["survey_checkpoint"]]
    assert checks == [30, 90]


def test_a_draft_cannot_be_given_to_anyone_until_hr_publishes_it(hr, draft, pick, settings):
    draft()
    assert "data_analyst" not in {t["key"] for t in hr.data("/hr/options")["templates"]}
    assert _joiner(hr, pick, settings).status_code == 422
    someone = hr.data("/hr/joiners")[0]["assignment_id"]
    switch = {"template_key": "data_analyst", "reason": "Moved"}
    assert hr.change(f"/hr/joiners/{someone}/template", switch).status_code == 422

    assert hr.change(f"{KEY}/publish").status_code == 422  # Nothing about the role yet.
    assert hr.change(f"{KEY}/tasks", STEP).status_code == 200
    assert hr.change(f"{KEY}/publish").status_code == 200
    assert hr.change(f"{KEY}/publish").status_code == 409
    assert "data_analyst" in {t["key"] for t in hr.data("/hr/options")["templates"]}
    assert _joiner(hr, pick, settings).status_code == 200
    row = next(j for j in hr.data("/hr/joiners") if j["full_name"] == "Arnav Pillai")
    plan = hr.data(f"/hr/joiners/{row['assignment_id']}")["tasks"]
    step = next(t for t in plan if t["title"] == STEP["title"])
    assert step["steps"] == STEP["steps"]
    # A plan in use can no longer lose steps or be thrown away.
    task = next(t for t in hr.data(KEY)["tasks"] if t["title"] == STEP["title"])
    assert task["can_remove"] is False
    assert hr.send_change("DELETE", f"{KEY}/tasks/{task['id']}").status_code == 409
    assert hr.send_change("DELETE", KEY).status_code == 409


def test_one_role_has_one_plan(hr, draft, pick):
    assert draft(designation="  software   ENGINEER ").status_code == 409
    assert draft().status_code == 200
    assert "draft" in draft(designation="data analyst").json()["error"]["message"]
    for bad in (
        {"designation": " "},
        {"designation": "x" * 121},
        {"designation": "<b>Analyst</b>"},
        {"department_id": pick("managers", "Rahul Verma")},
        {"brief": "x" * 501},
        {"status": "published"},
    ):
        assert draft(**{"designation": "Another Role"} | bad).status_code == 422, bad
    # Names that read the same as an address, or have no English letters, still get their own.
    assert draft(designation="Data-Analyst").status_code == 200
    assert draft(designation="डेटा विश्लेषक").status_code == 200
    assert len({t["key"] for t in hr.data("/hr/templates")}) == 9


def test_the_role_can_be_corrected_while_it_is_a_draft(hr, draft, pick):
    draft()
    body = {"designation": "Senior Data Analyst", "department_id": pick("departments", "HR")}
    assert hr.change(f"{KEY}/role", body).status_code == 200
    made = hr.data(KEY)
    assert (made["designation"], made["department_name"], made["brief"]) == (
        "Senior Data Analyst",
        "HR",
        None,
    )
    assert hr.change(f"{KEY}/role", body | {"designation": "Product Engineer"}).status_code == 409
    assert hr.change("/hr/templates/software_engineer/role", body).status_code == 409


def test_a_manager_fills_in_a_draft_and_sends_it_back(hr, browser, draft):
    draft(manager="Rahul Verma")
    rahul = browser("Rahul Verma")
    assert [t["key"] for t in rahul.data("/manager/templates")] == ["data_analyst"]
    mine = rahul.data(MINE)
    assert (mine["note"], mine["can_edit"]) == ("You know this work best.", True)
    assert rahul.change(f"{MINE}/send-back", {}).status_code == 422  # Nothing added yet.
    assert rahul.change(f"{MINE}/tasks", STEP).status_code == 200

    # While the manager has it, HR can read but not change it.
    assert hr.data(KEY)["can_edit"] is False
    for refused in (
        hr.change(f"{KEY}/tasks", STEP | {"title": "Another"}),
        hr.change(f"{KEY}/publish"),
        hr.send_change("DELETE", KEY),
    ):
        assert refused.status_code == 409

    assert rahul.change(f"{MINE}/send-back", {"note": "Ready"}).status_code == 200
    assert (_status(hr), hr.data(KEY)["note"]) == ("returned", "Ready")
    assert rahul.change(f"{MINE}/tasks", STEP | {"title": "Too late"}).status_code == 409
    assert rahul.change(f"{MINE}/send-back", {}).status_code == 409
    assert hr.change(f"{KEY}/publish").status_code == 200
    assert rahul.data(MINE)["can_edit"] is False


def test_a_manager_cannot_change_company_steps_or_publish(hr, browser, draft):
    draft(manager="Rahul Verma")
    rahul = browser("Rahul Verma")
    posh = next(t for t in rahul.data(MINE)["tasks"] if t["is_compliance"])
    assert (posh["can_edit"], posh["can_remove"]) == (False, False)
    assert rahul.change(f"{MINE}/tasks/{posh['id']}", STEP).status_code == 422
    assert rahul.send_change("DELETE", f"{MINE}/tasks/{posh['id']}").status_code == 422
    assert rahul.change(f"{MINE}/tasks", STEP | {"is_compliance": True}).status_code == 422
    # HR's own addresses, and publishing, are closed to a manager.
    assert rahul.change(f"{KEY}/publish").status_code == 403
    assert rahul.change(f"{MINE}/publish").status_code in (404, 405)
    assert rahul.change("/hr/templates", {}).status_code == 403


def test_other_people_never_see_a_draft(browser, draft):
    draft(manager="Rahul Verma")
    neha = browser("Neha Kapoor")
    assert neha.data("/manager/templates") == []
    assert neha.get(f"/api{MINE}").status_code == 404
    assert neha.change(f"{MINE}/tasks", STEP).status_code == 404
    assert neha.change(f"{MINE}/ideas", {}).status_code == 404
    # Nor can a manager open plans that were never handed over.
    assert neha.get("/api/manager/templates/software_engineer").status_code == 404
    joiner = browser("Aarav Mehta")
    assert joiner.get(f"/api{MINE}").status_code == 403
    assert joiner.get("/api/hr/templates").status_code == 403


def test_hr_can_change_the_manager_or_take_the_draft_back(hr, browser, draft, pick):
    draft(manager="Rahul Verma")
    rahul, neha = browser("Rahul Verma"), browser("Neha Kapoor")
    rahul.change(f"{MINE}/tasks", STEP)
    to = {"manager_id": pick("managers", "Neha Kapoor")}
    assert hr.change(f"{KEY}/hand-over", to).status_code == 200
    assert hr.change(f"{KEY}/hand-over", to).status_code == 409
    assert rahul.get(f"/api{MINE}").status_code == 404
    assert neha.data(MINE)["role_steps"] == 1  # The first manager's work is kept.
    assert hr.change(f"{KEY}/take-back").status_code == 200
    assert hr.change(f"{KEY}/take-back").status_code == 409
    assert neha.data("/manager/templates") == []
    assert (hr.data(KEY)["can_edit"], hr.data(KEY)["role_steps"]) == (True, 1)
    not_a_manager = {"manager_id": pick("buddies", "Isha Menon")}
    assert hr.change(f"{KEY}/hand-over", not_a_manager).status_code == 422
    assert hr.change("/hr/templates/software_engineer/hand-over", to).status_code == 409


def test_steps_can_be_removed_and_a_draft_discarded(hr, draft, session):
    draft()
    hr.change(f"{KEY}/tasks", STEP)
    tasks = {t["title"]: t for t in hr.data(KEY)["tasks"]}
    check_in = tasks["30-Day Experience Survey"]
    assert check_in["can_remove"] is False
    assert hr.send_change("DELETE", f"{KEY}/tasks/{check_in['id']}").status_code == 422
    path = f"{KEY}/tasks/{tasks[STEP['title']]['id']}"
    assert hr.send_change("DELETE", path).status_code == 200
    assert hr.send_change("DELETE", path).status_code == 404
    assert hr.data(KEY)["role_steps"] == 0
    assert hr.send_change("DELETE", KEY).status_code == 200
    assert hr.get(f"/api{KEY}").status_code == 404
    actions = session.scalars(select(AuditLog.action).where(AuditLog.entity_type == "template"))
    assert {"create", "discard"} <= set(actions)
    assert draft().status_code == 200  # The role can be started again.


def test_repeating_a_request_makes_one_draft(hr, pick):
    body = {"designation": "Data Analyst", "department_id": pick("departments", "Technology")}
    first = hr.change("/hr/templates", body, key="same-key-1")
    again = hr.change("/hr/templates", body, key="same-key-1")
    assert first.json()["data"] == again.json()["data"]


def test_smaller_steps_are_checked(hr, draft):
    draft()
    for bad in ([" "], ["x" * 201], ["Fine"] * 9):
        assert hr.change(f"{KEY}/tasks", STEP | {"steps": bad}).status_code == 422, bad


def _idea(title, **changes):
    idea = {
        "title": title,
        "summary": "Do this with your team.",
        "parts": ["Look at an example.", "Try it yourself."],
        "due_day": 20,
        "manager_gives": "",
        "hand_in": "",
    }
    return idea | changes


def _groq(*ideas):
    content = json.dumps({"ideas": list(ideas)})
    return lambda _: httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


GOOD = [
    _idea("Learn the sales data", manager_gives="Sales data link"),
    _idea("Build a small report", due_day=40, hand_in="Sales report"),
]


def test_ai_ideas_are_checked_one_by_one(ai, draft):
    draft()
    hr, sent = ai(
        "Meera Nair",
        _groq(
            *GOOD,
            _idea("Meet the sales team", due_day=3),
            _idea("POSH & PII Training"),  # Already planned.
            _idea("Learn sales data"),  # The first idea again.
            _idea("Open the wiki", summary="Go to https://evil.example.com now."),
            _idea("On day zero", due_day=0),
            _idea("Much later", due_day=200),
            _idea("Too thin", parts=["One."]),
        ),
    )
    found = hr.change(f"{KEY}/ideas", {}).json()["data"]
    assert (found["source"], found["degraded"]) == ("groq", False)
    assert [i["title"] for i in found["ideas"]] == [
        "Meet the sales team",
        "Learn the sales data",
        "Build a small report",
    ]
    assert [[m["title"] for m in i["materials"]] for i in found["ideas"]] == [
        [],
        ["Sales data link"],
        [],
    ]
    asked = [(i["documents"], i["requires_review"]) for i in found["ideas"]]
    assert asked == [([], False), ([], False), (["Sales report"], True)]
    for idea in found["ideas"]:
        owners = (idea["responsible"], idea["accountable"], idea["consulted"], idea["informed"])
        assert owners == ("joiner", "manager", ["buddy"], ["hr"])
        assert idea["from_role"] is None
    prompt = sent[0].content.decode()
    assert "Data Analyst" in prompt and "marketplace team" in prompt
    assert "Meera" not in prompt and "@" not in prompt
    # Nothing is saved until a person chooses.
    assert hr.data(KEY)["role_steps"] == 0


def test_without_ai_ideas_come_from_other_roles(ai, draft):
    draft(brief="Reads product numbers. Ask me at meera@example.com")
    for handler in (None, _groq(*GOOD), lambda _: httpx.Response(429)):
        hr, _ = ai("Meera Nair", handler)
        found = hr.change(f"{KEY}/ideas", {}).json()["data"]
        assert (found["source"], found["degraded"]) == ("fallback", True)
        assert 1 <= len(found["ideas"]) <= 6
        assert all(i["from_role"] for i in found["ideas"])
        titles = {i["title"] for i in found["ideas"]}
        assert not titles & {t["title"] for t in hr.data(KEY)["tasks"]}
    assert not titles & {
        i["title"]
        for i in hr.change(f"{KEY}/ideas", {"seen": list(titles)}).json()["data"]["ideas"]
    }


def test_chosen_ideas_are_added_together_or_not_at_all(browser, draft, session):
    draft(manager="Rahul Verma")
    rahul = browser("Rahul Verma")
    second = STEP | {"title": "Build a report", "due_day": 30}
    clash = {"tasks": [STEP, second, STEP]}
    assert rahul.change(f"{MINE}/ideas/add", clash).status_code == 409
    assert rahul.data(MINE)["role_steps"] == 0
    assert rahul.change(f"{MINE}/ideas/add", {"tasks": []}).status_code == 422
    assert rahul.change(f"{MINE}/ideas/add", {"tasks": [STEP, second]}).status_code == 200
    made = rahul.data(MINE)
    assert made["role_steps"] == 2
    days = [t["due_day"] for t in made["tasks"]]
    assert days == sorted(days)
    added = session.scalars(select(AuditLog.after).where(AuditLog.entity_type == "template_task"))
    assert sum(bool(a and a.get("suggested")) for a in added) == 2


def test_ideas_need_the_right_to_change_the_plan(hr, draft):
    draft(manager="Rahul Verma")
    assert hr.change(f"{KEY}/ideas", {}).status_code == 409
