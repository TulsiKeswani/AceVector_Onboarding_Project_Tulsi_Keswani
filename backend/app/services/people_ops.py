"""Changes HR makes. Each one is audited."""

import uuid
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import ConflictError, InvalidRequestError
from app.models import (
    Feedback,
    HrManagerNote,
    OnboardingAssignment,
    RaciTemplate,
    TaskInstance,
    User,
)
from app.models.enums import TaskStatus, TemplateStatus, UserRole
from app.schemas.common import Saved
from app.schemas.hr import NewJoinerIn, NoteIn, OwnersIn, SwitchTemplateIn
from app.services import audit
from app.services.coaching import change_buddy
from app.services.organisation import one_joiner
from app.services.progress import due_date_for
from app.services.provisioning import NewJoiner, active_manager, provision

# Nobody starts out late because HR added them close to their joining date.
CATCH_UP = timedelta(days=2)
EARLIEST_START, LATEST_START = timedelta(days=30), timedelta(days=365)


def check_joining_date(joining_date: date, today: date) -> None:
    if not today - EARLIEST_START <= joining_date <= today + LATEST_START:
        raise InvalidRequestError("Choose a joining date from the last 30 days or the next year.")


def add_joiner(session: Session, actor: Actor, body: NewJoinerIn, today: date) -> Saved:
    check_joining_date(body.joining_date, today)
    details = body.model_dump(exclude={"send_invite"})
    assignment = provision(session, actor, NewJoiner(**details, earliest_due=today + CATCH_UP))
    return Saved(id=assignment.id, status="added")


def send_note(session: Session, actor: Actor, body: NoteIn) -> Saved:
    if body.assignment_id is not None:
        assignment = one_joiner(session, actor, body.assignment_id)
        if assignment.manager_id != body.manager_id:
            raise InvalidRequestError("This joiner now has a different manager. Please refresh.")
    elif body.shared_with_joiner:
        raise InvalidRequestError("Choose a joiner before sharing the note with them.")
    manager = session.get(User, body.manager_id)
    if manager is None or not manager.is_active or manager.role != UserRole.MANAGER:
        raise InvalidRequestError("Choose an active manager.")
    note = HrManagerNote(author_id=actor.id, **body.model_dump())
    session.add(note)
    session.flush()
    after = {"manager_id": str(manager.id), "shared_with_joiner": body.shared_with_joiner}
    audit.record(session, actor, "hr_note", note.id, "send", after=after)
    return Saved(id=note.id, status="sent")


def _locked_joiner(
    session: Session, actor: Actor, assignment_id: uuid.UUID
) -> OnboardingAssignment:
    session.execute(
        select(OnboardingAssignment.id)
        .where(OnboardingAssignment.id == assignment_id)
        .with_for_update()
    )
    return one_joiner(session, actor, assignment_id)


def reassign(session: Session, actor: Actor, assignment_id: uuid.UUID, body: OwnersIn) -> Saved:
    """Change the manager, the buddy or both. The previous manager loses access at once."""
    assignment = _locked_joiner(session, actor, assignment_id)
    manager_id = body.manager_id if body.manager_id != assignment.manager_id else None
    buddy_id = body.buddy_id if body.buddy_id != assignment.buddy_id else None
    if manager_id is None and buddy_id is None:
        raise InvalidRequestError("Choose a different manager or buddy.")
    if manager_id is not None:
        manager = active_manager(session, manager_id, assignment.employee.department_id)
        before = {"manager_id": str(assignment.manager_id)}
        assignment.manager_id = manager.id
        session.flush()
        session.refresh(assignment, ["manager"])
        audit.record(
            session,
            actor,
            "assignment",
            assignment.id,
            "reassign_manager",
            before=before,
            after={"manager_id": str(manager.id)},
            reason=body.reason,
        )
    if buddy_id is not None:
        change_buddy(session, actor, assignment, buddy_id)
    return Saved(id=assignment.id, status="reassigned")


def switch_template(
    session: Session, actor: Actor, assignment_id: uuid.UUID, body: SwitchTemplateIn, today: date
) -> Saved:
    """Move a joiner to another role's fixed template, because HR decided to.

    Finished work and work waiting for a check stay as they are. Open steps take the new role's
    wording and guides but keep their status and due date, so nothing late is hidden.
    """
    assignment = _locked_joiner(session, actor, assignment_id)
    template = session.scalar(select(RaciTemplate).where(RaciTemplate.key == body.template_key))
    if template is None or template.status != TemplateStatus.PUBLISHED or not template.tasks:
        raise InvalidRequestError("Choose an existing onboarding template.")
    if template.id == assignment.template_id:
        raise ConflictError("This joiner is already on that template.")

    settled = {TaskStatus.SUBMITTED, TaskStatus.COMPLETED}
    discussed = set(
        session.scalars(select(Feedback.task_id).where(Feedback.assignment_id == assignment.id))
    )
    current = {t.definition.key: t for t in assignment.tasks}
    wanted = {d.key: d for d in template.tasks}
    moved = added = removed = 0
    for key, definition in wanted.items():
        task = current.get(key)
        if task is None:
            due = max(due_date_for(assignment.joining_date, definition.due_day), today + CATCH_UP)
            session.add(
                TaskInstance(
                    assignment_id=assignment.id, template_task_id=definition.id, due_date=due
                )
            )
            added += 1
        elif task.status not in settled:
            task.definition = definition
            moved += 1
    for key, task in current.items():
        untouched = task.status == TaskStatus.NOT_STARTED and not task.shared
        if key not in wanted and untouched and task.id not in discussed:
            session.delete(task)
            removed += 1

    before = {"template": assignment.template.key}
    assignment.template = template
    assignment.employee.designation = template.designation
    audit.record(
        session,
        actor,
        "assignment",
        assignment.id,
        "switch_template",
        before=before,
        after={"template": template.key, "changed": moved, "added": added, "removed": removed},
        reason=body.reason,
    )
    session.flush()
    session.expire(assignment)
    return Saved(id=assignment.id, status="template_switched")
