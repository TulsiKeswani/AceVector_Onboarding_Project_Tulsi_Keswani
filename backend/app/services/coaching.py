"""Changes a manager makes for their joiners. Each one is audited."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import ConflictError, ForbiddenError, InvalidRequestError, NotFoundError
from app.models import (
    BuddyCall,
    BuddySlot,
    Feedback,
    HrManagerNote,
    OnboardingAssignment,
    RiskAlert,
    SupportIntervention,
)
from app.models.enums import AlertStatus, CallStatus, InterventionStatus, InterventionType
from app.schemas.common import Saved
from app.schemas.manager import FeedbackIn, InterventionIn, OneOnOneIn
from app.services import audit
from app.services.tasks import valid_link
from app.services.team import can_be_buddy, managed, managed_joiner


def assign_buddy(
    session: Session, actor: Actor, assignment_id: uuid.UUID, buddy_id: uuid.UUID
) -> Saved:
    assignment = managed_joiner(session, actor, assignment_id, lock=True)
    change_buddy(session, actor, assignment, buddy_id)
    return Saved(id=assignment.id, status="buddy_assigned")


def change_buddy(
    session: Session, actor: Actor, assignment: OnboardingAssignment, buddy_id: uuid.UUID
) -> None:
    """The caller has checked that this person may do it, and locked the assignment."""
    if assignment.buddy_id == buddy_id:
        raise ConflictError("This person is already the buddy.")
    if not can_be_buddy(session, buddy_id):
        raise InvalidRequestError("Choose an active employee who has finished onboarding.")

    # A call with the previous buddy no longer makes sense, so the joiner picks a new time.
    calls = session.scalars(
        select(BuddyCall)
        .join(BuddySlot, BuddySlot.id == BuddyCall.slot_id)
        .where(
            BuddyCall.assignment_id == assignment.id,
            BuddyCall.status.in_((CallStatus.PENDING, CallStatus.CONFIRMED)),
            BuddySlot.starts_at > datetime.now(UTC),
        )
        .with_for_update(of=BuddyCall)
    )
    for call in calls:
        call.status = CallStatus.RESCHEDULED

    before = {"buddy_id": str(assignment.buddy_id) if assignment.buddy_id else None}
    assignment.buddy_id = buddy_id
    session.flush()
    session.refresh(assignment, ["buddy"])
    after = {"buddy_id": str(buddy_id)}
    audit.record(
        session, actor, "assignment", assignment.id, "assign_buddy", before=before, after=after
    )


def give_feedback(
    session: Session, actor: Actor, assignment_id: uuid.UUID, body: FeedbackIn
) -> Saved:
    assignment = managed_joiner(session, actor, assignment_id)
    if body.task_id is not None and body.task_id not in {t.id for t in assignment.tasks}:
        raise InvalidRequestError("That task is not on this joiner's plan.")
    item = Feedback(assignment_id=assignment.id, author_id=actor.id, **body.model_dump())
    session.add(item)
    session.flush()
    after = {"shared_with_joiner": body.shared_with_joiner}
    audit.record(session, actor, "feedback", item.id, "add", after=after)
    return Saved(id=item.id, status="saved")


def offer_support(
    session: Session, actor: Actor, assignment_id: uuid.UUID, body: InterventionIn
) -> Saved:
    """Record the support and move an open alert to "support sent". The plan is not changed."""
    assignment = managed_joiner(session, actor, assignment_id, lock=True)
    if body.scheduled_at is not None and body.scheduled_at <= datetime.now(UTC):
        raise InvalidRequestError("Choose a time in the future.")
    if body.type == InterventionType.RESOURCE and not body.resource_url:
        raise InvalidRequestError("Add the link you want to share.")
    if body.type == InterventionType.BUDDY_PAIRING and assignment.buddy_id is None:
        raise InvalidRequestError("Choose a buddy for this joiner first.")

    item = SupportIntervention(
        assignment_id=assignment.id,
        created_by=actor.id,
        type=body.type,
        message=body.message,
        resource_url=valid_link(body.resource_url) if body.resource_url else None,
        scheduled_at=body.scheduled_at,
    )
    session.add(item)
    session.flush()
    audit.record(session, actor, "intervention", item.id, "offer", after={"type": body.type.value})

    alert = session.scalar(
        select(RiskAlert)
        .where(RiskAlert.assignment_id == assignment.id, RiskAlert.status == AlertStatus.OPEN)
        .with_for_update()
    )
    if alert is not None:
        _change_alert(session, actor, alert, AlertStatus.SUPPORT_SENT)
    return Saved(id=item.id, status=item.status)


def _change_alert(session: Session, actor: Actor, alert: RiskAlert, status: AlertStatus) -> None:
    before = {"status": alert.status.value}
    alert.status = status
    after = {"status": status.value}
    audit.record(session, actor, "risk_alert", alert.id, status.value, before=before, after=after)


def _own_ids(actor: Actor) -> Select[uuid.UUID]:
    return managed(actor).with_only_columns(OnboardingAssignment.id)


def _own_support(session: Session, actor: Actor, intervention_id: uuid.UUID) -> SupportIntervention:
    item = session.scalar(
        select(SupportIntervention)
        .where(
            SupportIntervention.id == intervention_id,
            SupportIntervention.assignment_id.in_(_own_ids(actor)),
        )
        .with_for_update()
    )
    if item is None:
        raise NotFoundError("That support item was not found.")
    return item


def finish_support(session: Session, actor: Actor, intervention_id: uuid.UUID) -> Saved:
    item = _own_support(session, actor, intervention_id)
    if item.status == InterventionStatus.COMPLETED:
        raise ConflictError("This is already marked as done.")
    item.status = InterventionStatus.COMPLETED
    audit.record(session, actor, "intervention", item.id, "complete")
    return Saved(id=item.id, status=item.status)


def change_one_on_one(
    session: Session, actor: Actor, intervention_id: uuid.UUID, body: OneOnOneIn
) -> Saved:
    """Move a 1:1, or keep a private note on it. The rest of the plan stays as it is."""
    item = _own_support(session, actor, intervention_id)
    if item.type != InterventionType.ONE_ON_ONE:
        raise InvalidRequestError("Only a one-to-one has a time and private notes.")
    if body.scheduled_at is not None:
        if item.status == InterventionStatus.COMPLETED:
            raise ConflictError("This one-to-one is already marked as done.")
        if body.scheduled_at <= datetime.now(UTC):
            raise InvalidRequestError("Choose a time in the future.")
        before = {"scheduled_at": item.scheduled_at.isoformat() if item.scheduled_at else None}
        item.scheduled_at = body.scheduled_at
        item.status = InterventionStatus.OPEN  # The joiner has not seen the new time yet.
        after = {"scheduled_at": body.scheduled_at.isoformat()}
        audit.record(session, actor, "intervention", item.id, "move", before=before, after=after)
    if "private_note" in body.model_fields_set:
        if item.created_by != actor.id:
            raise ForbiddenError("Only the manager who planned this one-to-one can add notes.")
        item.private_note = body.private_note
        # The audit log says that a note was kept, never what it says.
        audit.record(session, actor, "intervention", item.id, "note")
    return Saved(id=item.id, status=item.status)


def resolve_alert(session: Session, actor: Actor, alert_id: uuid.UUID, note: str) -> Saved:
    alert = session.scalar(
        select(RiskAlert)
        .where(RiskAlert.id == alert_id, RiskAlert.assignment_id.in_(_own_ids(actor)))
        .with_for_update()
    )
    if alert is None:
        raise NotFoundError("That alert was not found.")
    if alert.status == AlertStatus.RESOLVED:
        raise ConflictError("This alert is already resolved.")
    alert.resolution_note, alert.resolved_at = note, datetime.now(UTC)
    # The note may mention private details, so the audit log only records the status.
    _change_alert(session, actor, alert, AlertStatus.RESOLVED)
    return Saved(id=alert.id, status=alert.status)


def read_note(session: Session, actor: Actor, note_id: uuid.UUID) -> Saved:
    note = session.scalar(
        select(HrManagerNote)
        .where(HrManagerNote.id == note_id, HrManagerNote.manager_id == actor.id)
        .with_for_update()
    )
    if note is None:
        raise NotFoundError("That note was not found.")
    if note.manager_read_at is None:
        note.manager_read_at = datetime.now(UTC)
        audit.record(session, actor, "hr_note", note.id, "read")
    return Saved(id=note.id, status="read")
