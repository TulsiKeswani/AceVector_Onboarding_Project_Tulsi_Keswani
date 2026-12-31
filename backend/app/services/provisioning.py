"""Creates a joiner, their assignment and their tasks in the caller's transaction."""

import uuid
from collections.abc import Sequence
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

REMOVED_EARLIER = (
    "Someone with this email was removed earlier. Restore them under Candidates, Removed people."
)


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
    return provision_all(session, actor, [joiner])[0]


def provision_all(
    session: Session, actor: Actor, joiners: Sequence[NewJoiner]
) -> list[OnboardingAssignment]:
    """Adds everyone or, if anything is wrong with one of them, nobody."""
    if actor.role != UserRole.HR:
        raise ForbiddenError("Only HR can add a new joiner.")

    # Everything is looked up at once, so a long list does not mean many trips to the database.
    templates = {
        t.key: t
        for t in session.scalars(
            select(RaciTemplate).where(RaciTemplate.key.in_({j.template_key for j in joiners}))
        )
    }
    emails = [j.email.strip().lower() for j in joiners]
    known = {
        email: is_active
        for email, is_active in session.execute(
            select(User.email, User.is_active).where(User.email.in_(emails))
        )
    }
    managers: dict[tuple[uuid.UUID, uuid.UUID], User] = {}

    assignments = []
    for joiner, email in zip(joiners, emails, strict=True):
        try:
            template = templates.get(joiner.template_key)
            if (
                template is None
                or template.status != TemplateStatus.PUBLISHED
                or not template.tasks
            ):
                raise InvalidRequestError("Choose an existing onboarding template.")
            pair = (joiner.manager_id, joiner.department_id)
            if pair not in managers:
                managers[pair] = active_manager(session, *pair)
            if joiner.buddy_id is not None and not can_be_buddy(session, joiner.buddy_id):
                raise InvalidRequestError("Choose an active employee who has finished onboarding.")
            if known.get(email) is False:
                raise InvalidRequestError(REMOVED_EARLIER)
            if email in known:
                raise InvalidRequestError("Someone with this email already exists.")
        except InvalidRequestError as error:
            if len(joiners) == 1:
                raise
            name = joiner.full_name.strip()
            raise InvalidRequestError(f"Nobody was added. {name}: {error}") from error
        known[email] = True
        assignments.append(_plan(joiner, email, template, managers[pair]))

    session.add_all(assignments)
    session.flush()
    for assignment in assignments:
        audit.record(
            session,
            actor,
            "assignment",
            assignment.id,
            "provision",
            after={"template": assignment.template.key, "task_count": len(assignment.tasks)},
        )
    session.flush()
    return assignments


def _plan(
    joiner: NewJoiner, email: str, template: RaciTemplate, manager: User
) -> OnboardingAssignment:
    earliest = joiner.earliest_due or date.min
    return OnboardingAssignment(
        employee=User(
            email=email,
            full_name=joiner.full_name.strip(),
            role=UserRole.EMPLOYEE,
            department_id=joiner.department_id,
            designation=template.designation,
            phone=joiner.phone,
        ),
        # The id alone, so nothing is saved before everyone has been checked.
        manager_id=manager.id,
        buddy_id=joiner.buddy_id,
        template_id=template.id,
        joining_date=joiner.joining_date,
        tasks=[
            TaskInstance(
                template_task_id=task.id,
                due_date=max(earliest, due_date_for(joiner.joining_date, task.due_day)),
            )
            for task in template.tasks
        ],
    )
