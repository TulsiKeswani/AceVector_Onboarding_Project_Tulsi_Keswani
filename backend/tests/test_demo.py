import pytest
from sqlalchemy import select

from app.core.settings import get_settings
from app.models import AuditLog


@pytest.fixture
def demo_on(settings):
    """Turns the controls on for the whole app."""

    def apply(browser):
        config = settings.model_copy(update={"demo_controls": True})
        browser.app.dependency_overrides[get_settings] = lambda: config
        return browser

    return apply


def _id(hr, name):
    return next(j for j in hr.data("/hr/joiners") if j["full_name"] == name)["assignment_id"]


def test_controls_are_off_by_default(browser):
    hr = browser("Meera Nair")
    joiner = _id(hr, "Aarav Mehta")
    assert hr.data("/auth/me")["demo_controls"] is False
    assert hr.get("/api/hr/demo").status_code == 404
    assert hr.post("/api/hr/demo/ai", json={"off": True}).status_code == 404
    for action in ("missed-training", "low-day-30"):
        assert hr.change(f"/hr/demo/{joiner}/{action}").status_code == 404


def test_only_hr_can_use_them(browser, demo_on):
    manager = demo_on(browser("Rahul Verma"))
    assert manager.data("/auth/me")["demo_controls"] is False
    assert manager.get("/api/hr/demo").status_code == 403


def test_missed_training_raises_an_alert_and_a_message(browser, demo_on, session):
    hr, manager = demo_on(browser("Meera Nair")), browser("Rahul Verma")
    joiner = _id(hr, "Aarav Mehta")
    options = hr.data("/hr/demo")
    assert "Aarav Mehta" in {p["full_name"] for p in options["missed_training"]}
    assert "Sneha Iyer" not in {p["full_name"] for p in options["missed_training"]}

    assert hr.change(f"/hr/demo/{joiner}/missed-training").status_code == 200
    assert hr.change(f"/hr/demo/{joiner}/missed-training").status_code == 422
    alert = next(a for a in manager.data("/manager/alerts"))
    assert "compliance_overdue" in {s["code"] for s in alert["signals"]}
    # The message goes to whoever holds the training up, which HR can see on the step.
    found = hr.data(f"/hr/joiners/{joiner}")
    training = next(t for t in found["tasks"] if t["is_compliance"] and t["is_overdue"])
    sent_to = [e["send_to"] for e in found["escalations"] if e["kind"] == "compliance_overdue"]
    assert sent_to == ([training["waiting_on"]] if training["waiting_on"] != "hr" else [])
    logs = session.scalars(select(AuditLog).where(AuditLog.action == "demo")).all()
    assert len(logs) == 1 and logs[0].reason


def test_low_day_30_answer_is_shared_with_the_manager_and_hr(browser, demo_on):
    hr, manager = demo_on(browser("Meera Nair")), browser("Rahul Verma")
    options = hr.data("/hr/demo")
    assert [p["full_name"] for p in options["low_day_30"]] == ["Aarav Mehta"]
    joiner = _id(hr, "Aarav Mehta")
    assert hr.change(f"/hr/demo/{joiner}/low-day-30").status_code == 200
    detail = manager.data(f"/manager/joiners/{joiner}")
    assert (detail["surveys"][0]["checkpoint_day"], detail["surveys"][0]["rating"]) == (30, 2)
    assert detail["alert"] is not None
    queue = hr.data("/hr/escalations?kind=low_check_in")
    assert [(i["joiner_name"], i["reason"]) for i in queue] == [
        ("Aarav Mehta", "Day 30 check-in score: 2/5")
    ]
    assert hr.data("/hr/overview")["surveys"]["average"] == 3.2
    wrong = _id(hr, "Kabir Malhotra")
    assert hr.change(f"/hr/demo/{wrong}/low-day-30").status_code == 422


def test_ai_can_be_switched_off_and_on(browser, demo_on):
    hr = demo_on(browser("Meera Nair"))
    assert hr.post("/api/hr/demo/ai", json={"off": True}).status_code == 204
    assert hr.data("/hr/demo")["ai_off"] is True
    brief = hr.post("/api/hr/today/brief").json()["data"]
    assert brief["degraded"] is True and brief["points"]
    assert hr.post("/api/hr/demo/ai", json={"off": False}).status_code == 204
    assert hr.data("/hr/demo")["ai_off"] is False
