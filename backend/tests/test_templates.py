"""Templates change for future joiners only; reassigning and switching are HR's own choice."""

import pytest

from app.models.enums import TaskStatus

STEP = {
    "title": "Security Basics",
    "summary": "Learn how to keep customer data safe.",
    "due_day": 10,
    "responsible": "joiner",
    "accountable": "hr",
    "consulted": ["buddy"],
    "informed": ["manager"],
    "is_compliance": True,
}


@pytest.fixture
def hr(browser):
    return browser("Meera Nair")


def _template(hr, key="software_engineer"):
    return hr.data(f"/hr/templates/{key}")


def _step(hr, title, key="software_engineer"):
    return next(t for t in _template(hr, key)["tasks"] if t["title"] == title)


def _body(step, **changes):
    return {k: step[k] for k in (*STEP, "requires_review")} | changes


def _joiner(hr, name):
    row = next(j for j in hr.data("/hr/joiners") if j["full_name"] == name)
    return hr.data(f"/hr/joiners/{row['assignment_id']}")


def _add_joiner(hr, settings, template="software_engineer"):
    options = hr.data("/hr/options")
    pick = lambda key, name: next(o["id"] for o in options[key] if o["name"] == name)  # noqa: E731
    body = {
        "full_name": "Arnav Pillai",
        "email": "arnav@example.com",
        "department_id": pick("departments", "Technology"),
        "template_key": template,
        "manager_id": pick("managers", "Rahul Verma"),
        "joining_date": settings.today().isoformat(),
        "send_invite": False,
    }
    assert hr.change("/hr/joiners", body).status_code == 200
    return _joiner(hr, "Arnav Pillai")


def test_templates_show_every_raci_owner(hr):
    listed = {t["designation"]: t for t in hr.data("/hr/templates")}
    assert (listed["Software Engineer"]["steps"], listed["Software Engineer"]["joiners"]) == (22, 1)
    posh = _step(hr, "POSH & PII Training")
    assert (posh["responsible"], posh["accountable"], posh["is_compliance"]) == (
        "joiner",
        "hr",
        True,
    )
    assert all(t["informed"] for t in _template(hr)["tasks"])
    assert hr.get("/api/hr/templates/chief_wizard").status_code == 404


def test_a_new_step_reaches_new_joiners_only(hr, settings):
    before = _joiner(hr, "Aarav Mehta")["tasks"]
    assert hr.change("/hr/templates/software_engineer/tasks", STEP).status_code == 200
    days = [t["due_day"] for t in _template(hr)["tasks"]]
    assert days == sorted(days)
    assert _step(hr, "Security Basics")["phase"] == "onboarding"
    assert _joiner(hr, "Aarav Mehta")["tasks"] == before
    assert "Security Basics" in {t["title"] for t in _add_joiner(hr, settings)["tasks"]}


def test_editing_a_step_never_changes_a_running_plan(hr, browser, settings):
    before = _joiner(hr, "Aarav Mehta")["tasks"]
    step = _step(hr, "POSH & PII Training")
    path = f"/hr/templates/software_engineer/tasks/{step['id']}"
    body = _body(step, title="POSH Training 2.0", due_day=9)
    assert hr.change(path, body).status_code == 200
    assert _joiner(hr, "Aarav Mehta")["tasks"] == before
    assert _template(hr)["steps"] == 22
    titles = {t["title"]: t["due_day"] for t in _add_joiner(hr, settings)["tasks"]}
    assert titles["POSH Training 2.0"] == 9
    assert "POSH & PII Training" not in titles
    # The old version is gone from the template, so an old screen cannot overwrite the new one.
    assert hr.change(path, body).status_code == 404


def test_steps_are_checked(hr):
    path = "/hr/templates/software_engineer/tasks"
    for bad in (
        {"due_day": 0},
        {"due_day": 91},
        {"accountable": "buddy"},
        {"responsible": "hr", "requires_review": True},
        {"consulted": ["joiner"]},
        {"informed": ["buddy"]},  # Already consulted.
        {"title": " "},
        {"survey_checkpoint": 30},
        {"documents": ["Address proof"]},  # Nobody would check it.
        {"documents": ["Address proof", "address proof"], "requires_review": True},
        {"documents": ["Address proof"], "requires_review": True, "responsible": "hr"},
    ):
        assert hr.change(path, STEP | bad).status_code == 422, bad
    assert (
        hr.change(path, STEP | {"title": "go-live, certification & welcome kit"}).status_code == 409
    )
    survey = _step(hr, "30-Day Experience Survey")
    edit = f"{path}/{survey['id']}"
    assert hr.change(edit, _body(survey, due_day=20)).status_code == 422
    assert hr.change(edit, _body(survey, responsible="hr", informed=["joiner"])).status_code == 422
    assert hr.change(edit, _body(survey)).status_code == 422  # Nothing changed.


def test_switching_keeps_finished_work_and_due_dates(hr, browser, task, session):
    waiting = task("Priya Nair", "job_training")
    old = {t["id"]: t for t in _joiner(hr, "Priya Nair")["tasks"]}
    joiner = _joiner(hr, "Priya Nair")["assignment_id"]
    path = f"/hr/joiners/{joiner}/template"
    assert hr.change(path, {"template_key": "product_associate"}).status_code == 422  # No reason.
    body = {"template_key": "product_associate", "reason": "Moved to the product team"}
    assert hr.change(path, body).status_code == 200
    detail = _joiner(hr, "Priya Nair")
    assert (detail["designation"], detail["template_key"]) == (
        "Product Associate",
        "product_associate",
    )
    new = {t["id"]: t for t in detail["tasks"]}
    assert new.keys() == old.keys()
    for task_id, before in old.items():
        after = new[task_id]
        assert (after["status"], after["due_date"]) == (before["status"], before["due_date"])
        if before["status"] == "completed":
            assert after["title"] == before["title"]
    assert new[str(waiting.id)]["title"] != old[str(waiting.id)]["title"]
    # Found by name: everything in one test is saved at the same time, so order is not certain.
    switch = next(h for h in detail["history"] if h["action"] == "switch_template")
    assert switch["reason"] == "Moved to the product team"
    assert hr.change(path, body).status_code == 409


def test_switching_adds_missing_steps_and_drops_untouched_ones(hr, session, task):
    hr.change("/hr/templates/product_associate/tasks", STEP)
    joiner = _joiner(hr, "Priya Nair")["assignment_id"]
    path = f"/hr/joiners/{joiner}/template"
    hr.change(path, {"template_key": "product_associate", "reason": "Moved"})
    added = next(t for t in _joiner(hr, "Priya Nair")["tasks"] if t["title"] == "Security Basics")
    assert added["is_overdue"] is False
    hr.change(path, {"template_key": "product_engineer", "reason": "Moved back"})
    assert "Security Basics" not in {t["title"] for t in _joiner(hr, "Priya Nair")["tasks"]}


def test_work_waiting_for_a_check_survives_a_switch(hr, task, session):
    submitted = task("Aarav Mehta", "role_shadowing")
    assert submitted.status == TaskStatus.SUBMITTED
    title = submitted.definition.title
    body = {"template_key": "product_associate", "reason": "Moved"}
    hr.change(f"/hr/joiners/{submitted.assignment_id}/template", body)
    session.expire_all()
    assert (submitted.status, submitted.definition.title) == (TaskStatus.SUBMITTED, title)


def test_a_new_manager_takes_over_and_the_old_one_loses_access(hr, browser):
    detail = _joiner(hr, "Aarav Mehta")
    options = hr.data("/hr/options")
    neha = next(m["id"] for m in options["managers"] if m["name"] == "Neha Kapoor")
    tara = next(m["id"] for m in options["managers"] if m["name"] == "Tara Bose")
    path = f"/hr/joiners/{detail['assignment_id']}/owners"
    for bad in (
        {"manager_id": neha},  # No reason.
        {"manager_id": tara, "reason": "x"},  # Works in another department.
        {"manager_id": detail["manager_id"], "reason": "x"},  # No change.
        {"buddy_id": neha, "reason": "x"},  # A manager is not a buddy.
        {"reason": "x"},
    ):
        assert hr.change(path, bad).status_code == 422, bad
    isha = next(b["id"] for b in options["buddies"] if b["name"] == "Isha Menon")
    body = {"manager_id": neha, "buddy_id": isha, "reason": "Team change"}
    assert hr.change(path, body).status_code == 200
    mine = f"/api/manager/joiners/{detail['assignment_id']}"
    assert browser("Rahul Verma").get(mine).status_code == 403
    assert browser("Neha Kapoor").get(mine).status_code == 200
    assert _joiner(hr, "Aarav Mehta")["buddy_name"] == "Isha Menon"
    actions = [h["action"] for h in _joiner(hr, "Aarav Mehta")["history"]]
    assert {"reassign_manager", "assign_buddy"} <= set(actions)


def test_candidates_can_be_found_by_role_stage_email_and_late_work(hr):
    def names(query):
        return {j["full_name"] for j in hr.data(f"/hr/joiners?{query}")}

    assert names("search=sneha.iyer@") == {"Sneha Iyer"}
    assert names("role=Product%20Engineer") == {"Priya Nair"}
    assert names("stage=day_1_15") == {"Priya Nair", "Sneha Iyer", "Kabir Malhotra"}
    assert names("stage=day_61_90") == {"Rohan Gupta"}
    assert "Sneha Iyer" in names("overdue=true")
    assert "Sneha Iyer" not in names("overdue=false")
    stages = hr.data("/hr/overview")["stages"]
    assert (stages["day_1_15"], stages["day_31_60"], stages["pre_joining"]) == (3, 1, 0)
