"""Takes someone out of onboarding and, if that was a mistake, brings them back.

Nothing is deleted. Their access stops at once, and everything open about them is closed.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from app.core.access import Actor
from app.core.errors import ForbiddenError, NotFoundError
from app.models import (
    BuddyCall,
    BuddySlot,
    Escalation,
    HrCall,
    OnboardingAssignment,
    RiskAlert,
    User,
)
from app.models.enums import (
    AlertStatus,
    AssignmentStatus,
    CallStatus,
    EscalationStatus,
    HrCallStatus,
)
from app.schemas.common import Pagination, Saved
from app.schemas.hr import RemovedJoinerOut
from app.services import audit
from app.services.organisation import one_joiner
from app.services.samples import is_sample

CLOSED_BECAUSE = "They were removed from onboarding."


def _lock(session: Session, assignment_id: uuid.UUID) -> None:
    session.execute(
        select(OnboardingAssignment.id)
        .where(OnboardingAssignment.id == assignment_id)
        .with_for_update()
    )


def remove(session: Session, actor: Actor, assignment_id: uuid.UUID, reason: str) -> Saved:
    _lock(session, assignment_id)
    assignment = one_joiner(session, actor, assignment_id)
    employee, now = assignment.employee, datetime.now(UTC)
    if not actor.with_password and is_sample(employee.email):
        raise ForbiddenError(
            "Everyone tries the platform with this sample person, so they cannot be removed here."
        )
    assignment.status = AssignmentStatus.REMOVED
    assignment.removed_at, assignment.removal_reason = now, reason
    # Every request checks this, so an open browser stops working too.
    employee.is_active = False
    employee.invite_hash = employee.invite_expires_at = None
    _close_everything(session, actor, assignment.id, now)
    audit.record(session, actor, "assignment", assignment.id, "remove", reason=reason)
    session.flush()
    return Saved(id=assignment.id, status="removed")


def _close_everything(
    session: Session, actor: Actor, assignment_id: uuid.UUID, now: datetime
) -> None:
    session.execute(
        update(HrCall)
        .where(HrCall.assignment_id == assignment_id, HrCall.status == HrCallStatus.PLANNED)
        .values(status=HrCallStatus.CANCELLED, changed_at=now)
    )
    # Frees the buddy's time for someone else.
    ahead = select(BuddySlot.id).where(BuddySlot.starts_at > now)
    session.execute(
        update(BuddyCall)
        .where(
            BuddyCall.assignment_id == assignment_id,
            BuddyCall.status.in_((CallStatus.PENDING, CallStatus.CONFIRMED)),
            BuddyCall.slot_id.in_(ahead),
        )
        .values(status=CallStatus.DECLINED, responded_at=now)
    )
    session.execute(
        update(RiskAlert)
        .where(RiskAlert.assignment_id == assignment_id, RiskAlert.status != AlertStatus.RESOLVED)
        .values(status=AlertStatus.RESOLVED, resolution_note=CLOSED_BECAUSE, resolved_at=now)
    )
    for old, new in (
        (EscalationStatus.PENDING, EscalationStatus.DISMISSED),
        (EscalationStatus.SENT, EscalationStatus.RESOLVED),
    ):
        session.execute(
            update(Escalation)
            .where(Escalation.assignment_id == assignment_id, Escalation.status == old)
            .values(status=new, resolution=CLOSED_BECAUSE, decided_by=actor.id, decided_at=now)
        )


def restore(session: Session, actor: Actor, assignment_id: uuid.UUID) -> Saved:
    """Their plan goes on where it stopped. Due dates stay, so late work is still shown as late."""
    _lock(session, assignment_id)
    assignment = session.scalar(
        select(OnboardingAssignment).where(
            OnboardingAssignment.id == assignment_id,
            OnboardingAssignment.status == AssignmentStatus.REMOVED,
        )
    )
    if assignment is None:
        raise NotFoundError("That person is not on the removed list.")
    assignment.status = AssignmentStatus.ACTIVE
    assignment.removed_at = assignment.removal_reason = None
    assignment.employee.is_active = True
    audit.record(session, actor, "assignment", assignment.id, "restore")
    session.flush()
    return Saved(id=assignment.id, status="restored")


def list_removed(
    session: Session, limit: int, offset: int
) -> tuple[list[RemovedJoinerOut], Pagination]:
    """The latest first."""
    found = session.scalars(
        select(OnboardingAssignment)
        .where(OnboardingAssignment.status == AssignmentStatus.REMOVED)
        .options(joinedload(OnboardingAssignment.employee).joinedload(User.department))
        .order_by(OnboardingAssignment.removed_at.desc(), OnboardingAssignment.id)
    ).all()
    rows = [
        RemovedJoinerOut(
            assignment_id=a.id,
            full_name=a.employee.full_name,
            email=a.employee.email,
            designation=a.employee.designation,
            department=a.employee.department.name,
            removed_at=a.removed_at,
            reason=a.removal_reason or "",
        )
        for a in found
        if a.removed_at is not None
    ]
    page = Pagination(limit=limit, offset=offset, total=len(rows))
    return rows[offset : offset + limit], page
