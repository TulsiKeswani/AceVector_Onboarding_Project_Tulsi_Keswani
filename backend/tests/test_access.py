import pytest

from app.core.access import (
    AccessLevel,
    Actor,
    DataArea,
    Relationship,
    TaskAction,
    access_level,
    allowed_task_actions,
    can_view_task,
    relationship_to,
    visible_assignments,
)
from app.models.enums import TaskStatus, UserRole

ALL = {"Aarav Mehta", "Priya Nair", "Rohan Gupta", "Sneha Iyer", "Kabir Malhotra"}


@pytest.mark.parametrize(
    ("viewer", "expected"),
    [
        ("Meera Nair", ALL),
        ("Rahul Verma", {"Aarav Mehta"}),
        ("Ananya Sharma", {"Rohan Gupta", "Sneha Iyer"}),
        ("Karan Joshi", {"Aarav Mehta"}),
        # Works in the HR department, but does not have the HR role.
        ("Sneha Iyer", {"Sneha Iyer"}),
        ("Tara Bose", set()),
    ],
)
def test_people_only_see_their_own_joiners(session, actor, viewer, expected):
    rows = session.scalars(visible_assignments(actor(viewer)))
    assert {a.employee.full_name for a in rows} == expected


N, L, F = AccessLevel.NONE, AccessLevel.LIMITED, AccessLevel.FULL
AREAS = list(DataArea)


@pytest.mark.parametrize(
    ("viewer", "levels"),
    [
        # profile, tasks, feedback, surveys, risk, interventions, buddy, hr notes, audit, review
        ("Aarav Mehta", [F, F, L, F, L, F, F, L, N, N]),
        ("Rahul Verma", [F, F, F, F, F, F, N, F, L, F]),
        ("Karan Joshi", [L, L, N, N, N, N, F, N, N, N]),
        ("Meera Nair", [F, F, L, L, L, L, N, F, F, L]),
        ("Neha Kapoor", [N] * 10),
        ("Priya Nair", [N] * 10),
    ],
)
def test_access_matrix(actor, assignment, viewer, levels):
    a = assignment("Aarav Mehta")
    assert [access_level(actor(viewer), a, area) for area in AREAS] == levels


def test_nobody_has_hr_power_over_their_own_onboarding(assignment):
    a = assignment("Sneha Iyer")
    promoted = Actor(id=a.employee_id, role=UserRole.HR)
    assert relationship_to(promoted, a) is Relationship.JOINER


def test_demoted_manager_loses_access(assignment):
    a = assignment("Aarav Mehta")
    assert relationship_to(Actor(id=a.manager_id, role=UserRole.EMPLOYEE), a) is None


def test_buddy_sees_only_buddy_tasks(actor, assignment):
    buddy = actor("Karan Joshi")
    visible = {t.definition.key for t in assignment("Aarav Mehta").tasks if can_view_task(buddy, t)}
    assert visible == {"manager_buddy_calls", "meet_buddy_team"}


def test_manager_reviews_work_and_joiner_cannot(actor, task):
    shadowing = task("Aarav Mehta", "role_shadowing")
    assert {TaskAction.APPROVE, TaskAction.REQUEST_CHANGES} <= allowed_task_actions(
        actor("Rahul Verma"), shadowing
    )
    assert allowed_task_actions(actor("Aarav Mehta"), shadowing) == set()
    assert allowed_task_actions(actor("Meera Nair"), shadowing) == set()


def test_only_hr_verifies_compliance(actor, task):
    posh = task("Sneha Iyer", "posh_pii_training")
    posh.status = TaskStatus.SUBMITTED
    assert allowed_task_actions(actor("Ananya Sharma"), posh) == {TaskAction.REMIND}
    assert allowed_task_actions(actor("Meera Nair"), posh) == {
        TaskAction.APPROVE,
        TaskAction.REQUEST_CHANGES,
        TaskAction.OVERRIDE,
    }


def test_hr_acts_for_it(actor, task):
    setup = task("Sneha Iyer", "workspace_setup")
    assert allowed_task_actions(actor("Meera Nair"), setup) == {
        TaskAction.START,
        TaskAction.SET_SESSION,
    }
    assert allowed_task_actions(actor("Sneha Iyer"), setup) == set()


def test_manager_covers_a_missing_buddy(actor, task):
    lunch = task("Priya Nair", "meet_buddy_team")
    manager = actor("Neha Kapoor")
    assert TaskAction.START not in allowed_task_actions(manager, lunch)
    lunch.assignment.buddy_id = None
    assert TaskAction.START in allowed_task_actions(manager, lunch)
