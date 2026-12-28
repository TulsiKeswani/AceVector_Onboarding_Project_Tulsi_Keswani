"""Why a late step is late, read from its own record. Nothing here is a guess."""

from collections import Counter
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta

from app.models import OnboardingAssignment, TaskInstance
from app.models.enums import DelayCause, InviteStatus, TaskParty, TaskStatus
from app.schemas.hr import DelayReasonOut, HolderOut
from app.services.progress import (
    asked_givers,
    is_overdue,
    session_is_ahead,
    waiting_on,
)

_SOON = timedelta(days=6)


def owner_name(owner: TaskParty, assignment: OnboardingAssignment) -> str:
    if owner == TaskParty.JOINER:
        return assignment.employee.full_name
    if owner == TaskParty.MANAGER:
        return assignment.manager.full_name
    if owner == TaskParty.BUDDY and assignment.buddy is not None:
        return assignment.buddy.full_name
    return "IT support" if owner == TaskParty.IT else "HR team"


def cannot_sign_in(assignment: OnboardingAssignment, today: date, now: datetime) -> str | None:
    """Why someone who has joined, or soon will, has no way in. None when nothing is wrong."""
    person = assignment.employee
    if person.password_hash is not None or assignment.joining_date > today + _SOON:
        return None
    if person.invite_status == InviteStatus.FAILED:
        return "Sign-up email failed"
    if person.invite_expires_at is not None:
        return "Sign-up link has expired" if person.invite_expires_at < now else None
    return "Not invited yet" if assignment.joining_date >= today else None


def _session_cause(task: TaskInstance) -> DelayCause | None:
    joiner_attends = task.definition.responsible == TaskParty.JOINER
    if not task.definition.needs_session:
        return None
    if task.session_at is None:
        # Someone else who has begun no longer needs a time.
        begun = task.status == TaskStatus.IN_PROGRESS and not joiner_attends
        return None if begun else DelayCause.NO_TIME
    if session_is_ahead(task):
        return DelayCause.SESSION_AHEAD
    # After a session that ends in a review, the joiner still has work to send.
    if joiner_attends and task.definition.requires_review:
        return None
    return DelayCause.NOT_CONFIRMED


def cause_of(task: TaskInstance, today: date) -> DelayCause | None:
    """What holds up a late step, in the same order as `waiting_on` finds who has to act."""
    if not is_overdue(task, today):
        return None
    if task.status == TaskStatus.SUBMITTED:
        return DelayCause.NOT_CHECKED
    if asked_givers(task):
        return DelayCause.NOT_GIVEN
    if task.definition.responsible == TaskParty.BUDDY and task.assignment.buddy_id is None:
        return DelayCause.NO_BUDDY
    if (session := _session_cause(task)) is not None:
        return session
    if waiting_on(task) == TaskParty.JOINER and cannot_sign_in(
        task.assignment, today, datetime.now(UTC)
    ):
        return DelayCause.CANNOT_SIGN_IN
    if task.status == TaskStatus.IN_PROGRESS:
        return DelayCause.SENT_BACK if task.rework_count else DelayCause.STARTED
    return DelayCause.NOT_STARTED


def reasons(tasks: Sequence[TaskInstance], today: date) -> list[DelayReasonOut]:
    """Most common first."""
    found = Counter(c for t in tasks if (c := cause_of(t, today)) is not None)
    order = list(DelayCause)
    ranked = sorted(found.items(), key=lambda item: (-item[1], order.index(item[0])))
    return [DelayReasonOut(cause=cause, steps=steps) for cause, steps in ranked]


def held_by(joiners: Sequence[OnboardingAssignment], today: date) -> list[HolderOut]:
    """Who the late steps wait on, by name. Whoever holds the most comes first."""
    found: dict[tuple[TaskParty, object], HolderOut] = {}
    for assignment in joiners:
        people = {
            TaskParty.JOINER: assignment.employee_id,
            TaskParty.MANAGER: assignment.manager_id,
            TaskParty.BUDDY: assignment.buddy_id,
        }
        for task in assignment.tasks:
            owner = waiting_on(task)
            if owner is None or not is_overdue(task, today):
                continue
            days = (today - task.due_date).days
            # Two people may share a name, so they are told apart by id.
            holder = found.setdefault(
                (owner, people.get(owner)),
                HolderOut(
                    owner=owner, name=owner_name(owner, assignment), steps=0, oldest_days=days
                ),
            )
            holder.steps += 1
            holder.oldest_days = max(holder.oldest_days, days)
    return sorted(found.values(), key=lambda h: (-h.steps, -h.oldest_days, h.name))
