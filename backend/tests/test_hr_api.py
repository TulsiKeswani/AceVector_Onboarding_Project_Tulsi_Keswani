import json
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models import AuditLog, HrManagerNote, OnboardingAssignment, RiskAlert, User
from app.models.enums import BlockerTag, TaskStatus

READS = ["overview", "joiners", "work", "suggested-notes", "notes", "options"]


@pytest.fixture
def hr(browser):
    return browser("Meera Nair")


def _row(hr, name):
    return next(j for j in hr.data("/hr/joiners") if j["full_name"] == name)


def _detail(hr, name):
    return hr.data(f"/hr/joiners/{_row(hr, name)['assignment_id']}")


def _new_joiner(hr, settings, **changes):
    options = hr.data("/hr/options")
    department = next(d["id"] for d in options["departments"] if d["name"] == "Product")
    return {
        "full_name": "Devika Shah",
        "email": "Devika.Shah@example.com",
        "department_id": department,
        "template_key": "product_associate",
        "manager_id": next(m["id"] for m in options["managers"] if m["name"] == "Tara Bose"),
        "joining_date": settings.today().isoformat(),
    } | changes


# Who may see what


@pytest.mark.parametrize("path", READS)
def test_only_the_hr_role_can_use_these_pages(browser, path):
    assert browser().get(f"/api/hr/{path}").status_code == 401
    # Ananya, Sneha and Divya work in the HR department, which gives no HR access.
    for name in ("Ananya Sharma", "Sneha Iyer", "Divya Rao", "Rahul Verma"):
        assert browser(name).get(f"/api/hr/{path}").status_code == 403


def test_others_cannot_make_hr_changes(browser, hr, settings):
    joiner = _row(hr, "Sneha Iyer")
    note = {"manager_id": joiner["manager_id"], "body": "Hello"}
    invite = f"/hr/joiners/{joiner['assignment_id']}/invite"
    for name in ("Ananya Sharma", "Sneha Iyer"):
        person = browser(name)
        assert person.change("/hr/joiners", _new_joiner(hr, settings)).status_code == 403
        assert person.change("/hr/notes", note).status_code == 403
        assert person.change(invite).status_code == 403


def test_private_details_never_reach_hr(hr, browser):
    manager = browser("Ananya Sharma")
    mine = next(j for j in manager.data("/manager/joiners") if j["full_name"] == "Sneha Iyer")
    base = f"/manager/joiners/{mine['assignment_id']}"
    manager.change(f"{base}/feedback", {"body": "SECRET-FEEDBACK", "shared_with_joiner": False})
    manager.change(f"{base}/support", {"type": "one_on_one", "message": "SECRET-SUPPORT"})

    pages = [hr.data(f"/hr/{path}") for path in READS] + [_detail(hr, "Sneha Iyer")]
    text = json.dumps(pages)
    for secret in ("SECRET", "waiting for system access", "pulse_low", "2/5", "penalty", "score"):
        assert secret not in text
    detail = pages[-1]
    assert detail["feedback_count"] == 1
    assert [(s["type"], s["status"]) for s in detail["support"]] == [("one_on_one", "open")]
    # Her low check-in is private, so nothing hints at it.
    assert "support_suggested" not in {s["code"] for s in detail["signals"]}


# Overview


def test_overview_matches_the_sample_joiners(hr):
    data = hr.data("/hr/overview")
    assert data["active_joiners"] == 5
    assert data["completion_percent"] == 62  # The average of 77, 45, 91, 36 and 59.
    assert sum(data["bands"].values()) == 5
    assert data["overdue"] == sum(o["tasks"] for o in data["overdue_by_owner"])
    assert "it" in {o["owner"] for o in data["overdue_by_owner"]}
    assert data["without_buddy"] == 0
    assert [p["phase"] for p in data["phases"]] == ["pre_joining", "onboarding", "post_onboarding"]
    plans = {j["assignment_id"]: j for j in hr.data("/hr/joiners?limit=100")}
    for n, stage in enumerate(data["phases"]):
        people = stage["people"]
        assert {p["assignment_id"] for p in people} == {
            key for key, j in plans.items() if j["phase"] == stage["phase"]
        }
        for key in ("completed", "total"):
            assert sum(p[key] for p in people) == stage[key]
            assert all(p[key] == plans[p["assignment_id"]]["phases"][n][key] for p in people)
        order = [(p["expected_phase"] is None, p["completed"] - p["total"]) for p in people]
        assert order == sorted(order)
        # Nobody moves on while a step of an earlier stage is open.
        for p in people:
            before = plans[p["assignment_id"]]["phases"][:n]
            assert all(b["completed"] == b["total"] for b in before)
    # The steps of every joiner, also those of stages they have not reached.
    for n, whole in enumerate(data["plan_phases"]):
        assert whole["phase"] == data["phases"][n]["phase"]
        for key in ("completed", "total"):
            assert whole[key] == sum(j["phases"][n][key] for j in plans.values())
    # Nobody is in two stages at once, and nobody is left out.
    everyone = [p["assignment_id"] for stage in data["phases"] for p in stage["people"]]
    assert sorted(everyone) == sorted(plans)
    # Aarav is on day 33 with onboarding steps open, and HR sees they should have moved on.
    behind = {
        p["full_name"]: (stage["phase"], p["current_day"], p["expected_phase"])
        for stage in data["phases"]
        for p in stage["people"]
        if p["expected_phase"]
    }
    assert behind == {"Aarav Mehta": ("onboarding", 33, "post_onboarding")}
    departments = {d["name"]: d for d in data["departments"]}
    assert {n: d["joiners"] for n, d in departments.items()} == {
        "Customer Success": 1,
        "HR": 2,
        "Technology": 2,
    }
    assert departments["Technology"]["completion_percent"] == 61
    assert {n: d["completed"] for n, d in departments.items()} == {
        "Customer Success": 13,
        "HR": 28,
        "Technology": 27,
    }
    assert sum(d["overdue"] for d in departments.values()) == data["overdue"]


def test_daily_progress_ends_at_the_overall_figure(hr):
    data = hr.data("/hr/overview")
    days = data["daily_progress"]
    assert len(days) == 30
    assert days == sorted(days, key=lambda d: d["day"])
    assert (days[-1]["percent"], days[-1]["joiners"]) == (data["completion_percent"], 5)
    assert days[-1]["planned"] == data["expected_percent"]
    assert days[0]["joiners"] == 2  # The other three plans started later.
    joiners = [d["joiners"] for d in days]
    assert joiners == sorted(joiners)


def test_survey_results_are_only_shown_for_groups(hr):
    data = hr.data("/hr/overview")
    reasons = data["surveys"].pop("reasons")
    assert data["surveys"] == {"responses": 4, "min_responses": 3, "average": 3.5}
    # One person each chose a blocker, so saying so could point to someone.
    assert reasons and not any(r["named"] for r in reasons)
    assert [r["joiners"] for r in reasons] == sorted((r["joiners"] for r in reasons), reverse=True)
    assert all(d["survey_average"] is None for d in data["departments"])


def test_reasons_match_the_lists_they_open(hr):
    found = {r["theme"]: r["joiners"] for r in hr.data("/hr/overview")["surveys"]["reasons"]}
    stuck = hr.data("/hr/today")["stuck"]
    assert found["missing_support"] == sum(bool(s["sessions"]) for s in stuck)
    waiting = hr.data("/hr/work?due=overdue&owner=it&limit=100")
    assert found["access_delay"] == len({w["assignment_id"] for w in waiting})


def test_an_answer_or_comment_changes_no_reason_until_enough_people_agree(hr, assignment, session):
    before = hr.data("/hr/overview")["surveys"]["reasons"]
    survey = assignment("Kabir Malhotra").surveys[-1]
    survey.blocker_tag, survey.comment = BlockerTag.WORKLOAD, "SECRET far too much to do"
    session.commit()
    assert hr.data("/hr/overview")["surveys"]["reasons"] == before
    assert "SECRET" not in json.dumps([hr.data("/hr/overview"), hr.data("/hr/today")])


# Joiners


def test_joiners_can_be_searched_and_filtered(hr):
    def names(query):
        return {j["full_name"] for j in hr.data(f"/hr/joiners?{query}")}

    assert len(names("")) == 5
    assert names("search=sneha") == {"Sneha Iyer"}
    assert names("search=ananya") == {"Sneha Iyer", "Rohan Gupta"}
    assert names("department=Technology") == {"Aarav Mehta", "Priya Nair"}
    assert names("phase=post_onboarding") == {"Rohan Gupta"}
    # Day 33, with onboarding steps still open.
    assert "Aarav Mehta" in names("phase=onboarding")
    assert names("band=delayed") == {"Sneha Iyer"}
    assert names("search=100%25_") == set()
    page = hr.get("/api/hr/joiners?limit=2&offset=4").json()
    assert (len(page["data"]), page["meta"]["pagination"]["total"]) == (1, 5)
    for bad in ("limit=0", "limit=101", "band=bad", "phase=x"):
        assert hr.get(f"/api/hr/joiners?{bad}").status_code == 422


def test_unknown_joiner_is_not_found(hr):
    missing = hr.data("/hr/options")["departments"][0]["id"]
    assert hr.get(f"/api/hr/joiners/{missing}").status_code == 404
    assert hr.change(f"/hr/joiners/{missing}/invite").status_code == 404


# Work


def test_work_names_who_it_is_waiting_on(hr):
    overdue = hr.data("/hr/work?due=overdue&limit=100")
    assert all(i["is_overdue"] for i in overdue)
    shadowing = next(i for i in overdue if i["joiner_name"] == "Aarav Mehta")
    assert (shadowing["owner"], shadowing["owner_name"]) == ("manager", "Rahul Verma")
    posh = next(i for i in overdue if i["is_compliance"])
    assert (posh["joiner_name"], posh["owner"]) == ("Sneha Iyer", "joiner")
    mine = hr.data("/hr/work?for_hr=true")
    assert mine and {i["owner"] for i in mine} <= {"hr", "it"}
    assert {i["owner"] for i in hr.data("/hr/work?owner=manager")} == {"manager"}
    assert not any(i["is_overdue"] for i in hr.data("/hr/work?due=soon"))


def test_hr_finishes_it_work_and_everyone_sees_it(hr, browser):
    task = next(i for i in hr.data("/hr/work?for_hr=true") if i["owner"] == "it")
    before = _row(hr, "Sneha Iyer")["completion_percent"]
    assert hr.change(f"/tasks/{task['task_id']}/start").status_code == 200
    assert hr.change(f"/tasks/{task['task_id']}/complete").status_code == 200
    assert task["task_id"] not in {i["task_id"] for i in hr.data("/hr/work?limit=100")}
    after = _row(hr, "Sneha Iyer")["completion_percent"]
    assert after == before + 5
    assert browser("Sneha Iyer").data("/me/journey")["completion_percent"] == after
    team = browser("Ananya Sharma").data("/manager/joiners")
    assert next(j for j in team if j["full_name"] == "Sneha Iyer")["completion_percent"] == after


def test_hr_approves_mandatory_training(hr, browser, assignment):
    posh = next(t for t in assignment("Sneha Iyer").tasks if t.definition.is_compliance)
    joiner = browser("Sneha Iyer")
    joiner.change(f"/tasks/{posh.id}/start")
    finish = "submit" if posh.definition.requires_review else "complete"
    done = {"text": "Finished every module."}
    assert joiner.change(f"/tasks/{posh.id}/{finish}", done).status_code == 200
    if finish == "submit":
        assert str(posh.id) in {i["task_id"] for i in hr.data("/hr/work?for_hr=true")}
        assert browser("Ananya Sharma").change(f"/tasks/{posh.id}/approve").status_code == 403
        assert hr.change(f"/tasks/{posh.id}/approve").status_code == 200
    assert "compliance_overdue" not in {s["code"] for s in _row(hr, "Sneha Iyer")["signals"]}


# Notes


def test_suggested_notes_explain_themselves_and_send_nothing(hr, session):
    notes = {n["joiner_name"]: n for n in hr.data("/hr/suggested-notes")}
    assert notes["Aarav Mehta"]["manager_name"] == "Rahul Verma"
    # Sneha's late steps wait on other people, so her manager is not asked about them.
    assert "Sneha Iyer" not in notes
    assert "waiting on you" in notes["Aarav Mehta"]["draft"]
    assert "Rohan Gupta" not in notes
    assert all(n["requires_human_approval"] for n in notes.values())
    assert session.scalars(select(HrManagerNote)).all() == []


def test_an_unanswered_alert_is_suggested_after_two_days(hr, assignment, session):
    hr.data("/hr/joiners")
    sneha = assignment("Sneha Iyer").id
    alert = session.scalars(select(RiskAlert).where(RiskAlert.assignment_id == sneha)).one()

    def reasons():
        found = hr.data("/hr/suggested-notes")
        return " ".join(r for n in found if n["joiner_name"] == "Sneha Iyer" for r in n["reasons"])

    assert "no response" not in reasons()
    alert.created_at = datetime.now(UTC) - timedelta(days=3)
    session.commit()
    assert "no response for 3 days" in reasons()


def test_a_note_reaches_the_manager_and_only_a_shared_one_reaches_the_joiner(hr, browser, session):
    joiner = _row(hr, "Sneha Iyer")
    base = {"manager_id": joiner["manager_id"], "assignment_id": joiner["assignment_id"]}
    private = base | {"body": "Please check in this week."}
    first = hr.change("/hr/notes", private, key="same-key-1")
    again = hr.change("/hr/notes", private, key="same-key-1")
    assert first.json()["data"] == again.json()["data"]
    hr.change("/hr/notes", base | {"body": "IT is on it.", "shared_with_joiner": True})

    received = browser("Ananya Sharma").data("/manager/notes")
    assert {n["body"] for n in received} == {"Please check in this week.", "IT is on it."}
    shown = browser("Sneha Iyer").data("/me/support")["hr_notes"]
    assert [n["body"] for n in shown] == ["IT is on it."]
    assert browser("Rahul Verma").data("/manager/notes") == []

    note = next(n for n in received if "check in" in n["body"])
    browser("Ananya Sharma").change(f"/manager/notes/{note['id']}/read")
    assert next(n for n in hr.data("/hr/notes") if n["id"] == note["id"])["read"] is True
    aarav = _row(hr, "Aarav Mehta")
    about = {"manager_id": aarav["manager_id"], "assignment_id": aarav["assignment_id"]}
    hr.change("/hr/notes", about | {"body": "Could you look at the late steps?"})
    suggestion = next(
        n for n in hr.data("/hr/suggested-notes") if n["joiner_name"] == "Aarav Mehta"
    )
    assert suggestion["last_note_at"] is not None
    logs = session.scalars(select(AuditLog).where(AuditLog.entity_type == "hr_note")).all()
    assert len(logs) == 4 and "check in" not in str([log.after for log in logs])


def test_notes_are_checked(hr, session):
    joiner = _row(hr, "Sneha Iyer")
    other = _row(hr, "Aarav Mehta")
    employee = session.scalars(select(User.id).where(User.full_name == "Divya Rao")).one()
    good = {"manager_id": joiner["manager_id"], "body": "Hello"}
    for bad in (
        good | {"body": "  "},
        good | {"body": "x" * 2001},
        good | {"shared_with_joiner": True},
        good | {"assignment_id": other["assignment_id"]},
        good | {"manager_id": str(employee)},
        good | {"author_id": str(employee)},
    ):
        assert hr.change("/hr/notes", bad).status_code == 422, bad


# Adding a joiner


def test_a_new_product_joiner_appears_for_everyone(hr, browser, settings, session):
    body = _new_joiner(hr, settings)
    saved = hr.change("/hr/joiners", body, key="add-devika-1")
    assert saved.status_code == 200, saved.text
    assert (
        hr.change("/hr/joiners", body, key="add-devika-1").json()["data"] == (saved.json()["data"])
    )
    detail = _detail(hr, "Devika Shah")
    assert (detail["designation"], len(detail["tasks"])) == ("Product Associate", 22)
    assert detail["email"] == "devika.shah@example.com"
    assert detail["can_sign_in"] is False
    # Their early steps would already be late, so they get two days to catch up.
    assert (detail["band"], detail["overdue"]) == ("on_track", 0)
    first = min(date.fromisoformat(t["due_date"]) for t in detail["tasks"])
    assert first == settings.today() + timedelta(days=2)
    assert "provision" in {h["action"] for h in detail["history"]}
    assert hr.data("/hr/overview")["without_buddy"] == 1

    manager = browser("Tara Bose")
    assert [j["full_name"] for j in manager.data("/manager/joiners")] == ["Devika Shah"]
    assert "assign_buddy" in {a["kind"] for a in manager.data("/manager/actions")}


def test_new_joiner_details_are_checked(hr, settings, session):
    good = _new_joiner(hr, settings)
    count = len(session.scalars(select(OnboardingAssignment)).all())
    rahul = next(m["id"] for m in hr.data("/hr/options")["managers"] if m["name"] == "Rahul Verma")
    for bad in (
        good | {"full_name": " "},
        good | {"email": "not-an-email"},
        good | {"email": "SNEHA.IYER@example.com"},
        good | {"template_key": "chief_wizard"},
        good | {"manager_id": rahul},  # Works in another department.
        good | {"joining_date": (settings.today() - timedelta(days=31)).isoformat()},
        good | {"joining_date": (settings.today() + timedelta(days=366)).isoformat()},
        good | {"role": "hr"},
    ):
        assert hr.change("/hr/joiners", bad).status_code == 422, bad
    assert len(session.scalars(select(OnboardingAssignment)).all()) == count


# Invites


def test_an_invite_link_works_once(hr, browser, settings, session):
    hr.change("/hr/joiners", _new_joiner(hr, settings))
    path = f"/hr/joiners/{_row(hr, 'Devika Shah')['assignment_id']}/invite"
    old = hr.change(path).json()["data"]["token"]
    token = hr.change(path).json()["data"]["token"]
    password = "a-long-new-password"

    def accept(value, chosen=password):
        return browser().post("/api/auth/accept-invite", json={"token": value, "password": chosen})

    assert accept(old).status_code == 422  # Replaced by the newer link.
    assert accept(token, "short").status_code == 422
    accepted = accept(token)
    assert accepted.status_code == 200
    assert accepted.json()["data"]["has_onboarding"] is True
    assert "HttpOnly" in accepted.headers["set-cookie"]
    assert accept(token).status_code == 422
    login = {"email": "devika.shah@example.com", "password": password}
    assert browser().post("/api/auth/login", json=login).status_code == 200
    assert hr.change(path).status_code == 409
    logs = session.scalars(select(AuditLog)).all()
    assert token not in str([(log.after, log.reason) for log in logs])


def test_an_expired_or_inactive_invite_is_refused(hr, browser, settings, session):
    hr.change("/hr/joiners", _new_joiner(hr, settings))
    path = f"/hr/joiners/{_row(hr, 'Devika Shah')['assignment_id']}/invite"
    token = hr.change(path).json()["data"]["token"]
    user = session.scalars(select(User).where(User.full_name == "Devika Shah")).one()
    body = {"token": token, "password": "a-long-new-password"}
    assert token not in (user.invite_hash or "")
    user.invite_expires_at = datetime.now(UTC) - timedelta(minutes=1)
    session.commit()
    assert browser().post("/api/auth/accept-invite", json=body).status_code == 422
    user.invite_expires_at, user.is_active = datetime.now(UTC) + timedelta(days=1), False
    session.commit()
    assert browser().post("/api/auth/accept-invite", json=body).status_code == 422


def test_overview_does_not_query_once_per_joiner(hr, session, settings):
    from sqlalchemy import event

    hr.data("/hr/overview")
    seen = []
    listener = lambda *args: seen.append(args[2])  # noqa: E731
    event.listen(session.get_bind().engine, "before_cursor_execute", listener)
    try:
        hr.data("/hr/overview")
        few = len(seen)
        for n in range(3):
            body = _new_joiner(hr, settings, email=f"p{n}@example.com")
            assert hr.change("/hr/joiners", body).status_code == 200
        hr.data("/hr/overview")
        seen.clear()
        hr.data("/hr/overview")
    finally:
        event.remove(session.get_bind().engine, "before_cursor_execute", listener)
    assert len(seen) <= few + 1


def test_completed_work_is_not_listed(hr, task, session):
    late = task("Sneha Iyer", "workspace_setup")
    late.status, late.completed_at = TaskStatus.COMPLETED, datetime.now(UTC)
    session.commit()
    assert str(late.id) not in {i["task_id"] for i in hr.data("/hr/work?limit=100")}
