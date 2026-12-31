"""HR can take someone out of onboarding, bring them back, and send a new password link."""

import json

import pytest
from sqlalchemy import select

from app.models import AuditLog, Escalation, HrCall, OnboardingAssignment, RiskAlert, User
from app.models.enums import AlertStatus, EscalationStatus, HrCallStatus
from tests.test_invites import _add, _body, mail  # noqa: F401

NAME = "Aarav Mehta"


@pytest.fixture
def hr(browser):
    return browser("Meera Nair")


def _remove(hr, joiner_id, reason="Offer withdrawn", **more):
    return hr.change(f"/hr/joiners/{joiner_id}/remove", {"reason": reason} | more)


def _names(browser, path):
    return {j["full_name"] for j in browser.data(path)}


def test_a_removed_joiner_loses_access_and_leaves_every_list(hr, browser, assignment, session):
    plan = assignment(NAME)
    joiner, manager = browser(NAME), browser(plan.manager.full_name)
    task = plan.tasks[0].id
    assert joiner.get("/api/me/journey").status_code == 200
    assert _remove(hr, plan.id).status_code == 200

    assert joiner.get("/api/me/journey").status_code == 401  # At once, not at the next sign-in.
    assert NAME not in _names(hr, "/hr/joiners?limit=100")
    assert NAME not in _names(manager, "/manager/joiners?limit=100")
    assert hr.get(f"/api/hr/joiners/{plan.id}").status_code == 404
    assert manager.get(f"/api/manager/joiners/{plan.id}").status_code == 403
    for person in (hr, manager):
        assert person.change(f"/tasks/{task}/remind", {}).status_code == 403
    shown = json.dumps([hr.data(p) for p in ("/hr/today", "/hr/work?limit=100", "/hr/overview")])
    assert NAME not in shown

    [removed] = hr.data("/hr/joiners/removed")
    assert (removed["full_name"], removed["reason"]) == (NAME, "Offer withdrawn")
    log = session.scalars(select(AuditLog).where(AuditLog.action == "remove")).one()
    assert (log.entity_id, log.reason) == (plan.id, "Offer withdrawn")


def test_everything_open_about_them_is_closed(hr, assignment, session):
    plan = assignment("Sneha Iyer")
    hr.data("/hr/today")  # Brings alerts and escalations up to date.
    _remove_as_password_hr(hr, plan, session)
    open_items = session.scalars(
        select(Escalation).where(
            Escalation.assignment_id == plan.id,
            Escalation.status.in_((EscalationStatus.PENDING, EscalationStatus.SENT)),
        )
    ).all()
    alerts = session.scalars(select(RiskAlert).where(RiskAlert.assignment_id == plan.id)).all()
    calls = session.scalars(select(HrCall).where(HrCall.assignment_id == plan.id)).all()
    assert open_items == []
    assert alerts and all(a.status == AlertStatus.RESOLVED for a in alerts)
    assert all(c.status != HrCallStatus.PLANNED for c in calls)


def _remove_as_password_hr(hr, plan, session):
    from app.core.access import Actor
    from app.services import removal

    user = session.scalars(select(User).where(User.full_name == "Meera Nair")).one()
    removal.remove(session, Actor.from_user(user, with_password=True), plan.id, "Left the company")


def test_visitors_cannot_remove_the_person_everyone_tries_the_platform_with(hr, assignment):
    answer = _remove(hr, assignment("Sneha Iyer").id)
    assert answer.status_code == 403
    assert "sample person" in answer.json()["error"]["message"]


def test_restoring_brings_the_same_plan_back(hr, browser, assignment, session):
    plan = assignment(NAME)
    before = {t.id: (t.status, t.due_date) for t in plan.tasks}
    joiner = browser(NAME)
    _remove(hr, plan.id)
    assert hr.change(f"/hr/joiners/{plan.id}/restore").status_code == 200
    assert hr.change(f"/hr/joiners/{plan.id}/restore").status_code == 404
    assert joiner.get("/api/me/journey").status_code == 200
    session.expire_all()
    again = session.get(OnboardingAssignment, plan.id)
    assert {t.id: (t.status, t.due_date) for t in again.tasks} == before
    assert hr.data("/hr/joiners/removed") == []


def test_a_reason_is_needed_and_only_hr_may_do_this(hr, browser, assignment):
    plan = assignment(NAME)
    assert _remove(hr, plan.id, reason="  ").status_code == 422
    assert _remove(browser(plan.manager.full_name), plan.id).status_code == 403
    assert _remove(browser(NAME), plan.id).status_code == 403


def test_adding_a_removed_person_again_points_to_restore(hr, assignment, settings):
    plan = assignment(NAME)
    _remove(hr, plan.id)
    answer = hr.change("/hr/joiners", _body(hr, settings, email=plan.employee.email))
    assert answer.status_code == 400 or answer.status_code == 422
    assert "Restore them" in answer.json()["error"]["message"]


def _signed_in_with_password(hr, session, settings):
    from app.api.deps import SESSION_COOKIE
    from app.core.security import create_token

    user = session.scalars(select(User).where(User.full_name == "Meera Nair")).one()
    hr.cookies.set(SESSION_COOKIE, create_token(user.id, settings, with_password=True))


def test_a_new_password_link_replaces_the_password_when_it_is_used(
    mail,  # noqa: F811
    browser,
    settings,
    session,
):
    hr, sent = mail()
    _signed_in_with_password(hr, session, settings)
    saved = _add(hr, settings)
    link = f"/hr/joiners/{saved['id']}/invite-email"

    def token():
        return json.loads(sent[-1].content)["textContent"].split("#")[1].split()[0]

    first = {"token": token(), "password": "the-first-password"}
    assert browser().post("/api/auth/accept-invite", json=first).status_code == 200
    assert hr.post(f"/api{link}").status_code == 200
    message = json.loads(sent[-1].content)
    assert message["subject"] == "Choose a new password for your AceVector portal"
    assert "Manager" not in message["textContent"]

    def sign_in(password):
        body = {"email": "devika.shah@example.com", "password": password}
        return browser().post("/api/auth/login", json=body).status_code

    assert sign_in("the-first-password") == 200  # Works until a new one is chosen.
    second = {"token": token(), "password": "the-second-password"}
    assert browser().post("/api/auth/accept-invite", json=second).status_code == 200
    assert (sign_in("the-first-password"), sign_in("the-second-password")) == (401, 200)
    # A link that HR could copy would let them read private answers.
    assert hr.post(f"/api/hr/joiners/{saved['id']}/invite").status_code == 409


def test_the_open_sample_account_cannot_send_a_password_link(mail, assignment):  # noqa: F811
    hr, sent = mail()
    answer = hr.post(f"/api/hr/joiners/{assignment(NAME).id}/invite-email")
    assert (answer.status_code, sent) == (403, [])


def test_a_sheet_says_when_someone_was_removed_earlier(hr, assignment):
    plan = assignment(NAME)
    _remove(hr, plan.id)
    person = {
        "row": 2,
        "full_name": NAME,
        "email": plan.employee.email,
        "role": "",
        "department": "",
    }
    answer = hr.post("/api/hr/candidate-sheets/check", json={"people": [person]})
    assert answer.status_code == 200, answer.text
    [found] = answer.json()["data"]["people"]
    assert found["already_added"] is False
    assert "Restore them" in found["problem"]
