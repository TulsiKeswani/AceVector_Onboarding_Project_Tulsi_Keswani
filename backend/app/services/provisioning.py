"""Creates a joiner, their assignment and their tasks in the caller's transaction."""

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import ForbiddenError, InvalidRequestError
from app.models import OnboardingAssignment, RaciTemplate, TaskInstance, User
from app.models.enums import UserRole
from app.services import audit
from app.services.progress import due_date_for


@dataclass(frozen=True)
class NewJoiner:
    full_name: str
    email: str
    department_id: uuid.UUID
    template_key: str
    manager_id: uuid.UUID
    joining_date: date
    buddy_id: uuid.UUID | None = None
    # Steps that would already be late when the joiner is added are due on this day instead.
    earliest_due: date | None = None


def provision(session: Session, actor: Actor, joiner: NewJoiner) -> OnboardingAssignment:
    if actor.role != UserRole.HR:
        raise ForbiddenError("Only HR can add a new joiner.")

    template = session.scalar(select(RaciTemplate).where(RaciTemplate.key == joiner.template_key))
    if template is None or not template.tasks:
        raise InvalidRequestError("Choose an existing onboarding template.")

    manager = session.get(User, joiner.manager_id)
    if manager is None or not manager.is_active or manager.role != UserRole.MANAGER:
        raise InvalidRequestError("Choose an active manager.")
    if manager.department_id != joiner.department_id:
        raise InvalidRequestError("The manager must be in the joiner's department.")

    if joiner.buddy_id is not None:
        buddy = session.get(User, joiner.buddy_id)
        if buddy is None or not buddy.is_active or buddy.role != UserRole.EMPLOYEE:
            raise InvalidRequestError("Choose an active employee as the buddy.")

    email = joiner.email.strip().lower()
    if session.scalar(select(User.id).where(User.email == email)):
        raise InvalidRequestError("Someone with this email already exists.")

    employee = User(
        email=email,
        full_name=joiner.full_name.strip(),
        role=UserRole.EMPLOYEE,
        department_id=joiner.department_id,
        designation=template.designation,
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
