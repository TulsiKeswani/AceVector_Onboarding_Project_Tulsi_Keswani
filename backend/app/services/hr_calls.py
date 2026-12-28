"""Calls between HR and one joiner. Their manager is never shown that one was planned."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import ConflictError, InvalidRequestError, NotFoundError
from app.core.settings import Settings
from app.models import HrCall, OnboardingAssignment
from app.models.enums import HrCallStatus
from app.schemas.common import Saved
from app.schemas.hr import HrCallIn
from app.services import audit, meetings
from app.services.organisation import one_joiner

# Two meetings that start closer than this would get in each other's way.
APART = timedelta(minutes=30)


def _check_time(
    session: Session,
    assignment: OnboardingAssignment,
    starts_at: datetime,
    settings: Settings,
    call_id: uuid.UUID | None = None,
) -> None:
    if starts_at <= datetime.now(UTC):
        raise InvalidRequestError("Choose a time in the future.")
    planned = meetings.upcoming(session, assignment, assignment.tasks, settings.today())
    if any(m.id != call_id and abs(m.starts_at - starts_at) < APART for m in planned):
        raise ConflictError("They already have another meeting around that time. Choose another.")


def plan(
    session: Session, actor: Actor, assignment_id: uuid.UUID, body: HrCallIn, settings: Settings
) -> Saved:
    assignment = one_joiner(session, actor, assignment_id)
    # Two HR people planning at once take turns.
    session.execute(
        select(OnboardingAssignment.id)
        .where(OnboardingAssignment.id == assignment.id)
        .with_for_update()
    )
    if meetings.planned_hr_calls(session, [assignment.id]):
        raise ConflictError("A call is already planned. Change it, or mark it as done first.")
    _check_time(session, assignment, body.starts_at, settings)
    call = HrCall(assignment_id=assignment.id, created_by=actor.id, **body.model_dump())
    session.add(call)
    session.flush()
    # The log says that a call was planned, never what it is about.
    audit.record(session, actor, "hr_call", call.id, "plan")
    return Saved(id=call.id, status=call.status)


def _planned(
    session: Session, actor: Actor, call_id: uuid.UUID
) -> tuple[HrCall, OnboardingAssignment]:
    call = session.scalar(select(HrCall).where(HrCall.id == call_id).with_for_update())
    if call is None:
        raise NotFoundError("That call was not found.")
    assignment = one_joiner(session, actor, call.assignment_id)
    if call.status != HrCallStatus.PLANNED:
        raise ConflictError("This call is already closed. Please refresh.")
    return call, assignment


def change(
    session: Session, actor: Actor, call_id: uuid.UUID, body: HrCallIn, settings: Settings
) -> Saved:
    call, assignment = _planned(session, actor, call_id)
    before = {"starts_at": call.starts_at.isoformat()}
    _check_time(session, assignment, body.starts_at, settings, call.id)
    call.topic, call.starts_at, call.place = body.topic, body.starts_at, body.place
    call.changed_at = datetime.now(UTC)
    after = {"starts_at": body.starts_at.isoformat()}
    audit.record(session, actor, "hr_call", call.id, "move", before=before, after=after)
    return Saved(id=call.id, status=call.status)


def close(session: Session, actor: Actor, call_id: uuid.UUID, status: HrCallStatus) -> Saved:
    call, _ = _planned(session, actor, call_id)
    if status == HrCallStatus.DONE and call.starts_at > datetime.now(UTC):
        raise InvalidRequestError("This call has not taken place yet. You can cancel it.")
    call.status, call.changed_at = status, datetime.now(UTC)
    action = "complete" if status == HrCallStatus.DONE else "cancel"
    audit.record(session, actor, "hr_call", call.id, action)
    return Saved(id=call.id, status=status)
