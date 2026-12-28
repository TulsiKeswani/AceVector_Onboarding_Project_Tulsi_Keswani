"""A manager can say they cannot write a plan, and HR is told who could be asked instead."""

import pytest
from sqlalchemy import select

from app.models import AuditLog, Department, RaciTemplate, TemplateDecline, User
from app.models.enums import TemplateStatus, UserRole
from app.services.plan_writers import suggest_writers

WHY = "My team has a release this month. I cannot do it before February."


@pytest.fixture
def technology(session):
    return session.scalars(select(Department).where(Department.name == "Technology")).one()


@pytest.fixture
def user(session):
    return lambda name: session.scalars(select(User).where(User.full_name == name)).one()


@pytest.fixture
def plan(session, technology, user):
    def make(role, manager=None, status=TemplateStatus.WITH_MANAGER):
        found = RaciTemplate(
            key=role.lower().replace(" ", "_"),
            designation=role,
            department_id=technology.id,
            status=status,
            manager_id=user(manager).id if manager else None,
        )
        session.add(found)
        session.commit()
        return found

    return make


@pytest.fixture
def more_managers(session, technology):
    """Four managers in Technology, as in a larger company."""
    for name in ("Asha Rao", "Vivek Nair"):
        session.add(
            User(
                full_name=name,
                email=f"{name.split()[0].lower()}@example.com",
                designation="Engineering Manager",
                department_id=technology.id,
                role=UserRole.MANAGER,
            )
        )
    session.commit()


@pytest.fixture
def suggested(session, actor, technology):
    def find(role="Data Analyst", key=None):
        return suggest_writers(session, actor("Meera Nair"), technology.id, role, key)

    return find


def test_someone_with_plans_to_write_comes_after_those_with_none(plan, more_managers, suggested):
    plan("Data Engineer", "Asha Rao")
    plan("Security Engineer", "Asha Rao")
    plan("Test Engineer", "Rahul Verma")
    found = suggested()
    near = [(w.name, w.plans_to_write) for w in found if w.in_department]
    # Nobody has guided an analyst. Neha has a joiner already, so Vivek has more room.
    assert near == [("Vivek Nair", 0), ("Neha Kapoor", 0), ("Rahul Verma", 1), ("Asha Rao", 2)]
    assert [w.in_department for w in found] == sorted(
        (w.in_department for w in found), reverse=True
    )


def test_a_similar_role_decides_between_equally_free_managers(more_managers, suggested):
    first = suggested("Product Engineer II")[0]
    assert (first.name, first.similar_role) == ("Neha Kapoor", "Product Engineer")
    # Words such as "associate" or "manager" do not make two roles alike.
    assert all(w.similar_role is None for w in suggested("Senior Associate Manager"))


def test_finished_plans_are_experience_and_not_work_to_do(plan, suggested):
    plan("Data Engineer", "Rahul Verma", TemplateStatus.PUBLISHED)
    first = suggested()[0]
    assert (first.name, first.plans_to_write, first.similar_role) == (
        "Rahul Verma",
        0,
        "Data Engineer",
    )


def test_the_current_holder_and_inactive_managers_are_left_out(session, plan, user, suggested):
    plan("Data Analyst", "Rahul Verma")
    user("Neha Kapoor").is_active = False
    session.commit()
    names = {w.name for w in suggested(key="data_analyst")}
    assert names.isdisjoint({"Rahul Verma", "Neha Kapoor", "Meera Nair"})


def test_a_manager_says_why_and_hr_asks_someone_else(browser, session, plan, user, suggested):
    found = plan("Data Analyst", "Rahul Verma")
    manager, hr = browser("Rahul Verma"), browser("Meera Nair")
    path = "/manager/templates/data_analyst"
    assert manager.change(f"{path}/decline", {"note": WHY}).status_code == 200

    # They no longer see it, and HR reads why.
    assert manager.data("/manager/templates") == []
    assert manager.change(f"{path}/decline", {"note": WHY}).status_code == 404
    seen = hr.data("/hr/templates/data_analyst")
    assert (seen["status"], seen["manager_name"], seen["can_edit"]) == ("declined", None, True)
    assert [(d["manager_name"], d["note"]) for d in seen["declines"]] == [("Rahul Verma", WHY)]
    log = session.scalars(select(AuditLog).where(AuditLog.entity_id == found.id)).all()
    assert [a.action for a in log] == ["decline"]
    assert WHY not in str([(a.before, a.after, a.reason) for a in log])

    last = suggested(key="data_analyst")[-1]
    assert (last.name, last.declined) == ("Rahul Verma", True)
    give = {"manager_id": str(user("Neha Kapoor").id)}
    assert hr.change("/hr/templates/data_analyst/hand-over", give).status_code == 200
    given = browser("Neha Kapoor").data("/manager/templates/data_analyst")
    assert (given["status"], given["declines"]) == ("with_manager", [])

    # HR can still take it back, and throwing the draft away takes the notes with it.
    assert hr.change("/hr/templates/data_analyst/take-back").status_code == 200
    assert hr.send_change("DELETE", "/hr/templates/data_analyst").status_code == 200
    assert session.scalars(select(TemplateDecline)).all() == []


@pytest.mark.parametrize("body", [{}, {"note": "   "}, {"note": "x" * 501}])
def test_a_reason_is_needed(browser, plan, body):
    plan("Data Analyst", "Rahul Verma")
    sent = browser("Rahul Verma").change("/manager/templates/data_analyst/decline", body)
    assert sent.status_code == 422


def test_only_the_manager_who_has_it_can_decline(browser, plan):
    plan("Data Analyst", "Rahul Verma")
    plan("Data Engineer", "Rahul Verma", TemplateStatus.RETURNED)
    body = {"note": WHY}
    path = "/manager/templates/data_analyst/decline"
    assert browser("Neha Kapoor").change(path, body).status_code == 404
    for who in ("Sneha Iyer", "Meera Nair"):
        assert browser(who).change(path, body).status_code == 403
    sent = browser("Rahul Verma").change("/manager/templates/data_engineer/decline", body)
    assert sent.status_code == 409


def test_only_hr_sees_how_busy_managers_are(browser, technology):
    path = f"/hr/plan-writers?department_id={technology.id}&role=Data%20Analyst"
    assert browser("Meera Nair").data(path)[0]["in_department"]
    for who in ("Rahul Verma", "Sneha Iyer"):
        assert browser(who).get(f"/api{path}").status_code == 403
