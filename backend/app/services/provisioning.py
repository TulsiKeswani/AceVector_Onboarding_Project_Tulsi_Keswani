"""Creates a joiner, their assignment and their tasks in the caller's transaction."""

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import ForbiddenError, InvalidRequestError
from app.models import OnboardingAssignment, RaciTemplate, TaskInstance, User
from app.models.enums import TemplateStatus, UserRole
from app.services import audit
from app.services.progress import due_date_for
from app.services.team import can_be_buddy


@dataclass(frozen=True)
class NewJoiner:
    full_name: str
    email: str
    department_id: uuid.UUID
    template_key: str
    manager_id: uuid.UUID
    joining_date: date
    buddy_id: uuid.UUID | None = None
    phone: str | None = None
    # Steps that would already be late when the joiner is added are due on this day instead.
    earliest_due: date | None = None


def active_manager(
    session: Session, user_id: uuid.UUID, department_id: uuid.UUID | None = None
) -> User:
    manager = session.get(User, user_id)
    if manager is None or not manager.is_active or manager.role != UserRole.MANAGER:
        raise InvalidRequestError("Choose an active manager.")
    if department_id is not None and manager.department_id != department_id:
        raise InvalidRequestError("The manager must be in the joiner's department.")
    return manager


def provision(session: Session, actor: Actor, joiner: NewJoiner) -> OnboardingAssignment:
    if actor.role != UserRole.HR:
        raise ForbiddenError("Only HR can add a new joiner.")

    template = session.scalar(select(RaciTemplate).where(RaciTemplate.key == joiner.template_key))
    if template is None or template.status != TemplateStatus.PUBLISHED or not template.tasks:
        raise InvalidRequestError("Choose an existing onboarding template.")

    manager = active_manager(session, joiner.manager_id, joiner.department_id)
    if joiner.buddy_id is not None and not can_be_buddy(session, joiner.buddy_id):
        raise InvalidRequestError("Choose an active employee who has finished onboarding.")

    email = joiner.email.strip().lower()
    if session.scalar(select(User.id).where(User.email == email)):
        raise InvalidRequestError("Someone with this email already exists.")

    employee = User(
        email=email,
        full_name=joiner.full_name.strip(),
        role=UserRole.EMPLOYEE,
        department_id=joiner.department_id,
        designation=template.designation,
        phone=joiner.phone,
    )
    session.add(employee)
    session.flush()

    assignment = OnboardingAssignment(
        employee=employee,
        manager=manager,
        buddy_id=joiner.buddy_id,
        template=template,
        joining_date=joiner.joining_date,
    )
    earliest = joiner.earliest_due or date.min
    assignment.tasks = [
        TaskInstance(
            definition=task, due_date=max(earliest, due_date_for(joiner.joining_date, task.due_day))
        )
        for task in template.tasks
    ]
    session.add(assignment)
    session.flush()
    audit.record(
        session,
        actor,
        "assignment",
        assignment.id,
        "provision",
        after={"template": template.key, "task_count": len(assignment.tasks)},
    )
    session.flush()
    return assignment
