"""The challenge brief, end to end: three dashboards working on the same records."""

from datetime import UTC, datetime, timedelta

import pytest

BRIEF = {
    "Aarav Mehta": ("Technology", "Software Engineer", "Rahul Verma", 77),
    "Priya Nair": ("Technology", "Product Engineer", "Neha Kapoor", 45),
    "Rohan Gupta": ("HR", "Talent Acquisition Associate", "Ananya Sharma", 91),
    "Sneha Iyer": ("HR", "People Operations Associate", "Ananya Sharma", 36),
    "Kabir Malhotra": ("Customer Success", "Customer Success Associate", "Vikram Singh", 59),
}


@pytest.fixture
def views(browser):
    """The same joiner as the joiner, their manager and HR see them."""
    hr = browser("Meera Nair")

    def look(name: str, manager: str) -> dict:
        rows = hr.data("/hr/joiners?limit=100")
        row = next(j for j in rows if j["full_name"] == name)
        path = row["assignment_id"]
        return {
            "joiner": browser(name).data("/me/journey"),
            "manager": browser(manager).data(f"/manager/joiners/{path}"),
            "hr": hr.data(f"/hr/joiners/{path}"),
        }

    return look


def _statuses(views: dict, title: str) -> set[str]:
    return {next(t["status"] for t in v["tasks"] if t["title"] == title) for v in views.values()}


@pytest.mark.parametrize("name", BRIEF)
def test_every_sample_joiner_is_the_same_in_all_three_dashboards(views, name):
    department, designation, manager, progress = BRIEF[name]
    seen = views(name, manager)
    assert {v["completion_percent"] for v in seen.values()} == {progress}
    assert {v["designation"] for v in seen.values()} == {designation}
    assert {v["department"] for v in seen.values()} == {department}
    titles = [{(t["title"], t["status"], t["due_date"]) for t in v["tasks"]} for v in seen.values()]
    assert titles[0] == titles[1] == titles[2]


def test_one_finished_task_changes_all_three_dashboards(browser, views):
    before = views("Sneha Iyer", "Ananya Sharma")
    task = next(t for t in before["joiner"]["tasks"] if t["title"] == "Business Orientation")
    assert _statuses(before, task["title"]) == {"not_started"}
    hr = browser("Meera Nair")
    late = hr.data("/hr/overview")["overdue"]

    # It is a meeting with HR, so HR says that it took place.
    assert browser("Sneha Iyer").change(f"/tasks/{task['id']}/complete").status_code == 403
    assert hr.change(f"/tasks/{task['id']}/complete").status_code == 200

    after = views("Sneha Iyer", "Ananya Sharma")
    assert _statuses(after, task["title"]) == {"completed"}
    assert {v["completion_percent"] for v in after.values()} == {41}
    assert hr.data("/hr/overview")["overdue"] == late - 1


def test_a_new_product_joiner_goes_from_invite_to_support(browser, settings):
    """HR adds them, they sign up, the manager and buddy help, and HR closes the loop."""
    hr, manager = browser("Meera Nair"), browser("Tara Bose")
    options = hr.data("/hr/options")
    # They joined two weeks ago, so the Day 7 and Day 14 check-ins are open.
    joined = settings.today() - timedelta(days=14)
    new = {
        "full_name": "Devika Shah",
        "email": "devika.shah@example.com",
        "department_id": next(d["id"] for d in options["departments"] if d["name"] == "Product"),
        "template_key": "product_associate",
        "manager_id": next(m["id"] for m in options["managers"] if m["name"] == "Tara Bose"),
        "joining_date": joined.isoformat(),
    }
    joiner_id = hr.change("/hr/joiners", new).json()["data"]["id"]
    token = hr.change(f"/hr/joiners/{joiner_id}/invite").json()["data"]["token"]
    devika = browser()
    sign_up = {"token": token, "password": "a-long-new-password"}
    assert devika.post("/api/auth/accept-invite", json=sign_up).status_code == 200
    journey = devika.data("/me/journey")
    assert "Shadow a Product Discovery Session" in {t["title"] for t in journey["tasks"]}

    # The manager is told there is no buddy, and chooses one.
    assert "assign_buddy" in {a["kind"] for a in manager.data("/manager/actions")}
    people = manager.data(f"/manager/joiners/{joiner_id}/buddy-options")
    arjun = next(p["id"] for p in people if p["full_name"] == "Arjun Das")
    chosen = manager.change(f"/manager/joiners/{joiner_id}/buddy", {"buddy_id": arjun})
    assert chosen.status_code == 200

    # The buddy offers a time and answers a question.
    buddy = browser("Arjun Das")
    # Well after the sample times, which would overlap at some hours of the day.
    starts = (datetime.now(UTC) + timedelta(days=10)).replace(microsecond=0).isoformat()
    slot = buddy.change("/mentoring/slots", {"starts_at": starts, "minutes": 30}).json()["data"]
    call = devika.change("/me/buddy/calls", {"slot_id": slot["id"]}).json()["data"]
    assert buddy.change(f"/mentoring/calls/{call['id']}/confirm").status_code == 200
    asked = devika.change("/me/buddy/questions", {"question": "Where are the design files?"})
    question = asked.json()["data"]["id"]
    answer = {"answer": "In the team folder."}
    assert buddy.change(f"/mentoring/questions/{question}/answer", answer).status_code == 200
    thread = devika.data("/me/buddy")
    assert thread["questions"][0]["answer"] == "In the team folder."
    assert thread["calls"][0]["status"] == "confirmed"

    # A missing link is asked for and added.
    task = next(t for t in journey["tasks"] if "request_link" in t["actions"])
    assert devika.change(f"/tasks/{task['id']}/request_link").status_code == 200
    assert "link" in {a["kind"] for a in manager.data("/manager/actions")}
    link = {"link": "https://example.com/session"}
    assert manager.change(f"/tasks/{task['id']}/attach_link", link).status_code == 200

    # A low check-in shared with both of them alerts the manager.
    low = {
        "checkpoint_day": 14,
        "rating": 2,
        "blocker_tag": "missing_support",
        "comment": "SHARED-WORDS",
        "visibility": "share_with_hr",
    }
    assert devika.change("/me/surveys", low).status_code == 200
    detail = manager.data(f"/manager/joiners/{joiner_id}")
    assert detail["surveys"][0]["comment"] == "SHARED-WORDS"
    # Their plan is on time, but the manager still hears about it.
    assert (detail["band"], detail["alert"]["status"]) == ("on_track", "open")
    asked = manager.post("/api/manager/ask", json={"question": "Who needs attention?"})
    assert "Devika Shah" in asked.json()["data"]["answer"]
    assert "SHARED-WORDS" in hr.get(f"/api/hr/joiners/{joiner_id}").text

    offer = {"type": "one_on_one", "message": "Let us talk tomorrow."}
    path = f"/manager/joiners/{joiner_id}/support"
    support = manager.change(path, offer).json()["data"]["id"]
    assert manager.data(f"/manager/joiners/{joiner_id}")["alert"]["status"] == "support_sent"
    assert devika.change(f"/me/interventions/{support}/acknowledge").status_code == 200
    seen = hr.data(f"/hr/joiners/{joiner_id}")["support"]
    assert [(s["type"], s["status"]) for s in seen] == [("one_on_one", "acknowledged")]

    # Everything is on record for HR, without the words anyone wrote.
    history = {e["action"] for e in hr.data(f"/hr/joiners/{joiner_id}")["history"]}
    assert {"provision", "invite", "assign_buddy", "request_link", "attach_link"} <= history
    assert {"offer", "acknowledge"} <= history
    assert "open" in history
    assert "Let us talk tomorrow" not in hr.get(f"/api/hr/joiners/{joiner_id}").text
