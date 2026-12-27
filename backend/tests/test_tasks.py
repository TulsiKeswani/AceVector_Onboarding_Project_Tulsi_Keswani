from datetime import timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.access import TaskAction
from app.core.errors import ForbiddenError, InvalidRequestError
from app.models import AuditLog, Feedback, User
from app.models.enums import TaskStatus
from app.services.progress import completion_percent
from app.services.provisioning import NewJoiner, provision
from app.services.tasks import perform


def test_approval_updates_the_shared_progress(session, actor, assignment, task):
    shadowing = task("Aarav Mehta", "role_shadowing")
    perform(session, actor("Rahul Verma"), shadowing.id, TaskAction.APPROVE)
    assert completion_percent(assignment("Aarav Mehta").tasks) == 80
    log = session.scalars(select(AuditLog).where(AuditLog.entity_id == shadowing.id)).one()
    assert (log.before["status"], log.after["status"]) == ("submitted", "completed")


def test_joiner_completes_a_simple_task(session, actor, task):
    me, orientation = actor("Sneha Iyer"), task("Sneha Iyer", "business_orientation")
    with pytest.raises(ForbiddenError):
        perform(session, me, orientation.id, TaskAction.COMPLETE)
    perform(session, me, orientation.id, TaskAction.START)
    perform(session, me, orientation.id, TaskAction.COMPLETE)
    assert orientation.status == TaskStatus.COMPLETED


def test_requesting_changes_needs_feedback_and_counts_rework(session, actor, task):
    manager, shadowing = actor("Rahul Verma"), task("Aarav Mehta", "role_shadowing")
    with pytest.raises(InvalidRequestError):
        perform(session, manager, shadowing.id, TaskAction.REQUEST_CHANGES, text="  ")
    perform(session, manager, shadowing.id, TaskAction.REQUEST_CHANGES, text="Private wording")
    assert (shadowing.status, shadowing.rework_count) == (TaskStatus.IN_PROGRESS, 1)
    assert session.scalars(select(Feedback).where(Feedback.task_id == shadowing.id)).one()
    log = session.scalars(select(AuditLog).where(AuditLog.entity_id == shadowing.id)).one()
    assert "Private wording" not in str([log.before, log.after, log.reason])


@pytest.mark.parametrize("viewer", ["Neha Kapoor", "Priya Nair", "Karan Joshi"])
def test_people_without_access_cannot_act(session, actor, task, viewer):
    with pytest.raises(ForbiddenError):
        perform(
            session, actor(viewer), task("Aarav Mehta", "role_shadowing").id, TaskAction.APPROVE
        )


@pytest.mark.parametrize(
    "link", ["javascript:alert(1)", "data:text/html,x", "https://", "http://[", "https://a b.com"]
)
def test_unsafe_links_are_rejected(session, actor, task, link):
    shadowing = task("Priya Nair", "role_shadowing")
    with pytest.raises(InvalidRequestError):
        perform(session, actor("Neha Kapoor"), shadowing.id, TaskAction.ATTACH_LINK, link=link)


def test_link_request_is_answered(session, actor, task):
    shadowing = task("Priya Nair", "role_shadowing")
    with pytest.raises(ForbiddenError):  # already requested
        perform(session, actor("Priya Nair"), shadowing.id, TaskAction.REQUEST_LINK)
    link = "https://example.com/release"
    perform(session, actor("Neha Kapoor"), shadowing.id, TaskAction.ATTACH_LINK, link=link)
    assert [item.url for item in shadowing.shared] == [link]


def test_extension_needs_a_later_date_and_reason(session, actor, task):
    go_live, manager = task("Aarav Mehta", "go_live"), actor("Rahul Verma")
    old = go_live.due_date
    with pytest.raises(InvalidRequestError):
        perform(session, manager, go_live.id, TaskAction.EXTEND, text="Leave", due_date=old)
    new = old + timedelta(days=7)
    perform(session, manager, go_live.id, TaskAction.EXTEND, text="Leave", due_date=new)
    log = session.scalars(select(AuditLog).where(AuditLog.entity_id == go_live.id)).one()
    assert (log.before["due_date"], log.after["due_date"]) == (old.isoformat(), new.isoformat())


def test_override_needs_a_reason(session, actor, task):
    kra, manager = task("Kabir Malhotra", "kra_alignment"), actor("Vikram Singh")
    done = TaskStatus.COMPLETED
    with pytest.raises(InvalidRequestError):
        perform(session, manager, kra.id, TaskAction.OVERRIDE, status=done)
    perform(session, manager, kra.id, TaskAction.OVERRIDE, status=done, text="Done offline")
    assert (kra.status, kra.override_reason) == (done, "Done offline")


@pytest.mark.parametrize(
    "statement", ["UPDATE audit_logs SET action = 'x'", "DELETE FROM audit_logs"]
)
def test_audit_log_cannot_be_changed(session, statement):
    with pytest.raises(DBAPIError, match="append-only"):
        session.execute(text(statement))


def _new_joiner(session, manager: str, **changes) -> NewJoiner:
    boss = session.scalars(select(User).where(User.full_name == manager)).one()
    values = {
        "full_name": "Devika Shah",
        "email": "Devika.Shah@example.com",
        "department_id": boss.department_id,
        "template_key": "product_associate",
        "manager_id": boss.id,
        "joining_date": boss.created_at.date(),
    }
    return NewJoiner(**(values | changes))


def test_product_joiner_gets_a_product_journey(session, actor):
    created = provision(session, actor("Meera Nair"), _new_joiner(session, "Tara Bose"))
    titles = {t.definition.key: t.definition.title for t in created.tasks}
    assert titles["job_training"] == "Product Management Training"
    assert completion_percent(created.tasks) == 0


def test_provisioning_rejects_bad_requests(session, actor):
    good = _new_joiner(session, "Tara Bose")
    with pytest.raises(ForbiddenError):
        provision(session, actor("Ananya Sharma"), good)
    hr = actor("Meera Nair")
    for changes in (
        {"email": "AARAV.mehta@example.com"},
        {"template_key": "missing"},
        {"manager_id": actor("Karan Joshi").id},
        {"manager_id": actor("Rahul Verma").id},
        {"buddy_id": actor("Rahul Verma").id},
    ):
        with pytest.raises(InvalidRequestError):
            provision(session, hr, _new_joiner(session, "Tara Bose", **changes))
