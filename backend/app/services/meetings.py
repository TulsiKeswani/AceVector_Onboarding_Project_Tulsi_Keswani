"""Everything planned at a set time for one joiner, with who planned it, in one list."""

import uuid
from collections.abc import Collection, Sequence
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.settings import get_settings
from app.models import (
    AuditLog,
    BuddyCall,
    BuddySlot,
    HrCall,
    OnboardingAssignment,
    SupportIntervention,
    TaskInstance,
    User,
)
from app.models.enums import (
    CallStatus,
    HrCallStatus,
    InterventionStatus,
    InterventionType,
    TaskParty,
    TaskStatus,
    UserRole,
)
from app.schemas.hr import HrCallOut
from app.schemas.joiner import MeetingOut
from app.services.progress import session_day


def _planner(
    assignment: OnboardingAssignment, user: User | None, role: TaskParty
) -> tuple[str, TaskParty]:
    """Their name, and who they are to the joiner. The role alone if nobody is on record."""
    if user is None:
        user = assignment.manager if role == TaskParty.MANAGER else None
        return (user.full_name if user else "HR", role)
    if user.id == assignment.buddy_id:
        return user.full_name, TaskParty.BUDDY
    return user.full_name, TaskParty.HR if user.role == UserRole.HR else TaskParty.MANAGER


def _sessions(
    session: Session, assignment: OnboardingAssignment, tasks: Sequence[TaskInstance], today: date
) -> list[MeetingOut]:
    ahead = [
        t
        for t in tasks
        if t.status in {TaskStatus.NOT_STARTED, TaskStatus.IN_PROGRESS}
        and (day := session_day(t)) is not None
        and day >= today
    ]
    if not ahead:
        return []
    rows = session.execute(
        select(AuditLog.entity_id, User)
        .join(User, User.id == AuditLog.actor_id)
        .where(
            AuditLog.entity_type == "task",
            AuditLog.entity_id.in_([t.id for t in ahead]),
            AuditLog.action == "set_session",
        )
        .order_by(AuditLog.created_at)
    )
    # The latest change wins.
    planned_by = {task_id: user for task_id, user in rows}
    found = []
    for task in ahead:
        name, role = _planner(assignment, planned_by.get(task.id), task.definition.accountable)
        found.append(
            MeetingOut.model_validate(
                {
                    "id": task.id,
                    "kind": "session",
                    "task_id": task.id,
                    "title": task.definition.title,
                    "about": task.definition.summary,
                    "starts_at": task.session_at,
                    "ends_at": None,
                    "place": task.session_place,
                    "planned_by": name,
                    "planned_by_role": role,
                }
            )
        )
    return found


def _with_manager(
    session: Session, assignment: OnboardingAssignment, midnight: datetime
) -> list[MeetingOut]:
    rows = session.execute(
        select(SupportIntervention, User)
        .join(User, User.id == SupportIntervention.created_by)
        .where(
            SupportIntervention.assignment_id == assignment.id,
            SupportIntervention.status != InterventionStatus.COMPLETED,
            SupportIntervention.scheduled_at >= midnight,
        )
    )
    found = []
    for item, user in rows:
        name, role = _planner(assignment, user, TaskParty.MANAGER)
        with_buddy = item.type == InterventionType.BUDDY_PAIRING
        found.append(
            MeetingOut.model_validate(
                {
                    "id": item.id,
                    "kind": "one_on_one",
                    "title": "Time with your buddy" if with_buddy else f"One-to-one with {name}",
                    "about": item.message,
                    "starts_at": item.scheduled_at,
                    "planned_by": name,
                    "planned_by_role": role,
                }
            )
        )
    return found


def _buddy_calls(session: Session, assignment: OnboardingAssignment) -> list[MeetingOut]:
    """The buddy offers the time and the joiner books it, so it needs the buddy's yes."""
    rows = session.execute(
        select(BuddyCall, BuddySlot, User)
        .join(BuddySlot, BuddySlot.id == BuddyCall.slot_id)
        .join(User, User.id == BuddySlot.buddy_id)
        .where(
            BuddyCall.assignment_id == assignment.id,
            BuddyCall.status.in_((CallStatus.PENDING, CallStatus.CONFIRMED)),
            BuddySlot.ends_at > datetime.now(UTC),
        )
    )
    return [
        MeetingOut(
            id=call.id,
            kind="buddy_call",
            title=f"Call with {buddy.full_name}",
            starts_at=slot.starts_at,
            ends_at=slot.ends_at,
            planned_by=assignment.employee.full_name,
            planned_by_role=TaskParty.JOINER,
            waiting_for=buddy.full_name if call.status == CallStatus.PENDING else None,
        )
        for call, slot, buddy in rows
    ]


def planned_hr_calls(
    session: Session, assignment_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, HrCallOut]:
    """For HR's own pages. A joiner has at most one."""
    rows = session.execute(
        select(HrCall, User.full_name)
        .join(User, User.id == HrCall.created_by)
        .where(HrCall.assignment_id.in_(assignment_ids), HrCall.status == HrCallStatus.PLANNED)
    )
    return {
        call.assignment_id: HrCallOut(
            id=call.id,
            topic=call.topic,
            starts_at=call.starts_at,
            place=call.place,
            planned_by=name,
        )
        for call, name in rows
    }


def _with_hr(
    session: Session, assignment: OnboardingAssignment, midnight: datetime
) -> list[MeetingOut]:
    return [
        MeetingOut(
            id=call.id,
            kind="hr_call",
            title=f"Call with {call.planned_by}",
            about=call.topic,
            starts_at=call.starts_at,
            place=call.place,
            planned_by=call.planned_by,
            planned_by_role=TaskParty.HR,
        )
        for call in planned_hr_calls(session, [assignment.id]).values()
        if call.starts_at >= midnight
    ]


def upcoming(
    session: Session, assignment: OnboardingAssignment, tasks: Sequence[TaskInstance], today: date
) -> list[MeetingOut]:
    """Soonest first. Today's stay until the day is over or someone marks them as done."""
    zone = ZoneInfo(get_settings().app_timezone)
    midnight = datetime.combine(today, datetime.min.time(), zone)
    found = [
        *_sessions(session, assignment, tasks, today),
        *_with_manager(session, assignment, midnight),
        *_buddy_calls(session, assignment),
        *_with_hr(session, assignment, midnight),
    ]
    return sorted(found, key=lambda m: (m.starts_at, m.title))
