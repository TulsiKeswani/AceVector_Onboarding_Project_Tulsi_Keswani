"""Who may see and do what. The only place these rules live (architecture.md section 9)."""

import uuid
from dataclasses import dataclass
from enum import IntEnum, StrEnum

from sqlalchemy import Select, false, or_, select

from app.core.errors import ForbiddenError
from app.models import OnboardingAssignment, SharedItem, TaskInstance, TemplateTask, User
from app.models.enums import AssignmentStatus, TaskParty, TaskStatus, UserRole
from app.services.progress import (
    awaits_session,
    confirmed_by,
    session_is_ahead,
    session_was_held,
    waiting_on,
)


@dataclass(frozen=True)
class Actor:
    """The signed-in person. Always built from the database, never from client input."""

    id: uuid.UUID
    role: UserRole
    # False for a sample account, which anyone can open without a password.
    with_password: bool = False

    @classmethod
    def from_user(cls, user: User, *, with_password: bool = False) -> "Actor":
        if not user.is_active:
            raise ForbiddenError("This account is not active.")
        return cls(id=user.id, role=user.role, with_password=with_password)


class Relationship(StrEnum):
    JOINER = "joiner"
    MANAGER = "manager"
    BUDDY = "buddy"
    HR = "hr"


class DataArea(StrEnum):
    PROFILE = "profile"
    TASKS = "tasks"
    FEEDBACK = "feedback"
    SURVEYS = "surveys"
    RISK = "risk"
    INTERVENTIONS = "interventions"
    BUDDY_THREAD = "buddy_thread"
    HR_NOTES = "hr_notes"
    AUDIT = "audit"
    REVIEW = "review"


class AccessLevel(IntEnum):
    NONE = 0
    LIMITED = 1
    FULL = 2


_NONE, _LIMITED, _FULL = AccessLevel.NONE, AccessLevel.LIMITED, AccessLevel.FULL
_R = Relationship

# Anything not listed is NONE.
ACCESS_MATRIX: dict[DataArea, dict[Relationship, AccessLevel]] = {
    DataArea.PROFILE: {_R.JOINER: _FULL, _R.MANAGER: _FULL, _R.BUDDY: _LIMITED, _R.HR: _FULL},
    DataArea.TASKS: {_R.JOINER: _FULL, _R.MANAGER: _FULL, _R.BUDDY: _LIMITED, _R.HR: _FULL},
    DataArea.FEEDBACK: {_R.JOINER: _LIMITED, _R.MANAGER: _FULL, _R.HR: _LIMITED},
    DataArea.SURVEYS: {_R.JOINER: _FULL, _R.MANAGER: _FULL, _R.HR: _LIMITED},
    DataArea.RISK: {_R.JOINER: _LIMITED, _R.MANAGER: _FULL, _R.HR: _LIMITED},
    DataArea.INTERVENTIONS: {_R.JOINER: _FULL, _R.MANAGER: _FULL, _R.HR: _LIMITED},
    DataArea.BUDDY_THREAD: {_R.JOINER: _FULL, _R.BUDDY: _FULL},
    DataArea.HR_NOTES: {_R.JOINER: _LIMITED, _R.MANAGER: _FULL, _R.HR: _FULL},
    DataArea.REVIEW: {_R.MANAGER: _FULL, _R.HR: _LIMITED},
    DataArea.AUDIT: {_R.MANAGER: _LIMITED, _R.HR: _FULL},
}


def relationship_to(actor: Actor, assignment: OnboardingAssignment) -> Relationship | None:
    """The actor's single relationship to a joiner, or None for an outsider.

    JOINER is checked first so nobody gains HR or manager powers over their own onboarding.
    """
    if assignment.status == AssignmentStatus.REMOVED:
        return None  # Nobody can open anything of someone whom HR has removed.
    if actor.id == assignment.employee_id:
        return Relationship.JOINER
    if actor.id == assignment.manager_id and actor.role == UserRole.MANAGER:
        return Relationship.MANAGER
    if actor.id == assignment.buddy_id:
        return Relationship.BUDDY
    if actor.role == UserRole.HR:
        return Relationship.HR
    return None


def access_level(actor: Actor, assignment: OnboardingAssignment, area: DataArea) -> AccessLevel:
    relationship = relationship_to(actor, assignment)
    if relationship is None:
        return AccessLevel.NONE
    return ACCESS_MATRIX[area].get(relationship, AccessLevel.NONE)


def visible_assignments(actor: Actor) -> Select[OnboardingAssignment]:
    """Base query for every joiner list, so scoping happens in the database."""
    query = select(OnboardingAssignment).where(
        OnboardingAssignment.status != AssignmentStatus.REMOVED
    )
    if actor.role == UserRole.HR:
        return query
    scopes = [
        OnboardingAssignment.employee_id == actor.id,
        OnboardingAssignment.buddy_id == actor.id,
        OnboardingAssignment.manager_id == actor.id if actor.role == UserRole.MANAGER else false(),
    ]
    return query.where(or_(*scopes))


def can_view_task(actor: Actor, task: TaskInstance) -> bool:
    level = access_level(actor, task.assignment, DataArea.TASKS)
    if level is AccessLevel.LIMITED:
        return task.definition.responsible == TaskParty.BUDDY
    return level is AccessLevel.FULL


class TaskAction(StrEnum):
    START = "start"
    COMPLETE = "complete"
    SUBMIT = "submit"
    APPROVE = "approve"
    REQUEST_CHANGES = "request_changes"
    REQUEST_LINK = "request_link"
    ATTACH_LINK = "attach_link"
    SET_SESSION = "set_session"
    MISSED_SESSION = "missed_session"
    REMIND = "remind"
    EXTEND = "extend"
    OVERRIDE = "override"


def acts_for(relationship: Relationship, assignment: OnboardingAssignment) -> set[TaskParty]:
    """Which RACI parties this relationship stands in for."""
    parties = {TaskParty(relationship.value)}
    if relationship is Relationship.HR:
        parties.add(TaskParty.IT)  # IT has no login.
    if relationship is Relationship.MANAGER and assignment.buddy_id is None:
        parties.add(TaskParty.BUDDY)
    return parties


def can_add_files(actor: Actor, task: TaskInstance) -> bool:
    """The joiner's own files, on a step that someone checks, until it is sent."""
    return (
        relationship_to(actor, task.assignment) is Relationship.JOINER
        and task.definition.responsible == TaskParty.JOINER
        and task.definition.requires_review
        and task.status in {TaskStatus.NOT_STARTED, TaskStatus.IN_PROGRESS}
        and not awaits_session(task)
    )


def can_open_files(actor: Actor, task: TaskInstance) -> bool:
    """The joiner always. Whoever checks the step, once it was sent to them. Nobody else."""
    relationship = relationship_to(actor, task.assignment)
    if relationship is None:
        return False
    if relationship is Relationship.JOINER:
        return True
    checks = task.definition.accountable in acts_for(relationship, task.assignment)
    return checks and task.submitted_at is not None


def can_give(actor: Actor, task: TaskInstance, title: str) -> bool:
    """Something the plan asks for by name, from the person it asks."""
    relationship = relationship_to(actor, task.assignment)
    if relationship is None or task.status == TaskStatus.COMPLETED:
        return False
    parties = {p.value for p in acts_for(relationship, task.assignment)}
    return any(m["title"] == title and m["given_by"] in parties for m in task.definition.materials)


def can_open_shared(
    actor: Actor, assignment: OnboardingAssignment, task: TaskInstance | None, item: SharedItem
) -> bool:
    """The joiner, their manager and HR. What HR gives, such as a letter, is not the manager's."""
    relationship = relationship_to(actor, assignment)
    if relationship is Relationship.MANAGER and task is not None and item.answers is not None:
        return not any(
            m["title"] == item.answers and m["given_by"] == TaskParty.HR.value
            for m in task.definition.materials
        )
    return relationship in {Relationship.JOINER, Relationship.MANAGER, Relationship.HR}


def _can_have_link(definition: TemplateTask) -> bool:
    """Planned to need one, or the joiner's own work, where the need often shows up later."""
    return any(m["given_by"] != "company" for m in definition.materials) or (
        definition.responsible == TaskParty.JOINER
        and definition.survey_checkpoint is None
        and not definition.is_compliance
    )


def allowed_task_actions(actor: Actor, task: TaskInstance) -> set[TaskAction]:
    """Everything the actor may do to this task right now, given its current status."""
    relationship = relationship_to(actor, task.assignment)
    if relationship is None:
        return set()

    definition = task.definition
    parties = acts_for(relationship, task.assignment)
    is_open = task.status != TaskStatus.COMPLETED
    actions: set[TaskAction] = set()

    host = confirmed_by(task)
    if host is not None:
        # Whoever holds the session says it took place, never the joiner alone.
        if host in parties and is_open and not session_is_ahead(task):
            actions.add(TaskAction.COMPLETE)
    elif definition.responsible in parties and not awaits_session(task):
        if task.status == TaskStatus.NOT_STARTED:
            actions.add(TaskAction.START)
        elif (
            task.status == TaskStatus.IN_PROGRESS
            and definition.survey_checkpoint is None
            and not session_is_ahead(task)
        ):
            # Survey tasks complete when the survey itself is submitted.
            actions.add(TaskAction.SUBMIT if definition.requires_review else TaskAction.COMPLETE)

    if definition.accountable in parties and task.status == TaskStatus.SUBMITTED:
        actions |= {TaskAction.APPROVE, TaskAction.REQUEST_CHANGES}

    if _can_have_link(definition) and is_open:
        if relationship is Relationship.MANAGER:
            actions.add(TaskAction.ATTACH_LINK)
        elif (
            relationship is Relationship.JOINER
            and task.link_requested_at is None
            and not task.shared
        ):
            actions.add(TaskAction.REQUEST_LINK)

    if (
        definition.needs_session
        and definition.accountable in parties
        and task.status in {TaskStatus.NOT_STARTED, TaskStatus.IN_PROGRESS}
    ):
        actions.add(TaskAction.SET_SESSION)
        if definition.responsible == TaskParty.JOINER and session_was_held(task):
            actions.add(TaskAction.MISSED_SESSION)
    if (
        relationship is Relationship.MANAGER
        and waiting_on(task) in {TaskParty.HR, TaskParty.IT, TaskParty.BUDDY}
        and not session_is_ahead(task)
    ):
        actions.add(TaskAction.REMIND)

    exception_owner = Relationship.HR if definition.is_compliance else Relationship.MANAGER
    # Nobody else can answer a check-in. Refusing always also hides whether one was sent.
    if relationship is exception_owner and definition.survey_checkpoint is None:
        actions.add(TaskAction.OVERRIDE)
        if is_open and not definition.is_compliance:
            actions.add(TaskAction.EXTEND)
    return actions
