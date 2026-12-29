"""The joiner's support hub: people, support actions, shared notes and resources."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import ConflictError, NotFoundError
from app.models import (
    Escalation,
    HrManagerNote,
    OnboardingAssignment,
    Resource,
    SupportIntervention,
    User,
)
from app.models.enums import (
    EscalationKind,
    EscalationStatus,
    InterventionStatus,
    InterventionType,
    TaskParty,
)
from app.schemas.common import Pagination, Saved
from app.schemas.joiner import (
    HrMessageOut,
    HrNoteOut,
    InterventionOut,
    ResourceOut,
    SupportOut,
)
from app.services import audit
from app.services.journey import own_assignment, person_card, resource_out, shared_feedback

# Enough for anyone who needs help, and a stop for a stuck button.
MAX_WAITING = 5


def intervention_out(item: SupportIntervention) -> InterventionOut:
    return InterventionOut(
        id=item.id,
        type=item.type,
        status=item.status,
        message=item.message,
        resource_url=item.resource_url,
        scheduled_at=item.scheduled_at,
        created_at=item.created_at,
    )


def _shared_notes(assignment: OnboardingAssignment) -> Select[HrManagerNote]:
    return select(HrManagerNote).where(
        HrManagerNote.assignment_id == assignment.id, HrManagerNote.shared_with_joiner
    )


def _from_queue(session: Session, assignment: OnboardingAssignment) -> list[Escalation]:
    """Messages HR approved for this joiner: private ones, and about their own late steps."""
    query = select(Escalation).where(
        Escalation.assignment_id == assignment.id,
        Escalation.sent_to == assignment.employee_id,
        Escalation.sent_at.is_not(None),
    )
    return list(session.scalars(query))


def _messages_to_hr(session: Session, assignment: OnboardingAssignment) -> list[HrMessageOut]:
    rows = session.execute(
        select(Escalation, User.full_name)
        .outerjoin(User, User.id == Escalation.sent_by)
        .where(
            Escalation.assignment_id == assignment.id,
            Escalation.kind == EscalationKind.JOINER_MESSAGE,
        )
        .order_by(Escalation.created_at.desc())
    )
    return [
        HrMessageOut(
            id=m.id,
            body=m.joiner_message or "",
            created_at=m.created_at,
            reply=m.message if m.sent_at else None,
            replied_by=name if m.sent_at else None,
            replied_at=m.sent_at,
            closed=m.status in {EscalationStatus.RESOLVED, EscalationStatus.DISMISSED},
        )
        for m, name in rows
    ]


def write_to_hr(session: Session, actor: Actor, message: str) -> Saved:
    """A private message on any day. It joins HR's queue, and the manager is never told."""
    assignment = own_assignment(session, actor)
    # Two messages at once wait for each other here, so the limit holds.
    session.execute(
        select(OnboardingAssignment.id)
        .where(OnboardingAssignment.id == assignment.id)
        .with_for_update()
    )
    waiting = session.scalar(
        select(func.count()).where(
            Escalation.assignment_id == assignment.id,
            Escalation.kind == EscalationKind.JOINER_MESSAGE,
            Escalation.status == EscalationStatus.PENDING,
        )
    )
    if waiting and waiting >= MAX_WAITING:
        raise ConflictError(f"HR has {waiting} messages from you and will answer those first.")
    first = assignment.employee.full_name.split()[0]
    item = Escalation(
        assignment_id=assignment.id,
        kind=EscalationKind.JOINER_MESSAGE,
        confidential=True,
        send_to=TaskParty.JOINER,
        joiner_message=message,
        reason="Private message to HR",
        message=f"Hello {first}, thank you for telling us. Only HR can see your message, and your "
        "manager has not been told. We would like to talk with you privately. Please tell us a "
        "time that suits you.",
        task_ids=[],
        source="fallback",
        updated_at=datetime.now(UTC),
    )
    session.add(item)
    session.flush()
    # What was written stays out of the audit log.
    audit.record(session, actor, "escalation", item.id, "write_to_hr")
    return Saved(id=item.id, status=item.status)


def build_support(session: Session, actor: Actor) -> SupportOut:
    return support_of(session, own_assignment(session, actor))


def support_of(session: Session, assignment: OnboardingAssignment) -> SupportOut:
    interventions = session.scalars(
        select(SupportIntervention)
        .where(SupportIntervention.assignment_id == assignment.id)
        .order_by(SupportIntervention.created_at.desc())
    )
    notes = [
        HrNoteOut(
            id=n.id,
            body=n.body,
            created_at=n.created_at,
            acknowledged=n.joiner_acknowledged_at is not None,
        )
        for n in session.scalars(_shared_notes(assignment))
    ]
    notes += [
        HrNoteOut(
            id=m.id,
            body=m.message,
            created_at=m.sent_at,
            acknowledged=True,
            confidential=m.confidential,
            from_queue=True,
        )
        for m in _from_queue(session, assignment)
        # An answer to the joiner's own message is shown under that message.
        if m.sent_at and m.kind != EscalationKind.JOINER_MESSAGE
    ]
    return SupportOut(
        manager=person_card(assignment.manager),
        buddy=person_card(assignment.buddy) if assignment.buddy else None,
        interventions=[intervention_out(i) for i in interventions],
        feedback=shared_feedback(session, assignment),
        hr_notes=sorted(notes, key=lambda n: n.created_at, reverse=True),
        hr_messages=_messages_to_hr(session, assignment),
    )


def acknowledge_intervention(session: Session, actor: Actor, intervention_id: uuid.UUID) -> Saved:
    assignment = own_assignment(session, actor)
    item = session.scalar(
        select(SupportIntervention)
        .where(
            SupportIntervention.id == intervention_id,
            SupportIntervention.assignment_id == assignment.id,
        )
        .with_for_update()
    )
    if item is None:
        raise NotFoundError("That support item was not found.")
    if item.status == InterventionStatus.OPEN:
        item.status = InterventionStatus.ACKNOWLEDGED
        audit.record(session, actor, "intervention", item.id, "acknowledge")
    return Saved(id=item.id, status=item.status)


def _help_requests() -> Select[SupportIntervention]:
    """What managers raised with IT or HR that nobody has dealt with yet."""
    return select(SupportIntervention).where(
        SupportIntervention.type == InterventionType.ESCALATION,
        SupportIntervention.status != InterventionStatus.COMPLETED,
    )


def help_requests(
    session: Session, joiners: Sequence[OnboardingAssignment]
) -> list[SupportIntervention]:
    query = _help_requests().where(SupportIntervention.assignment_id.in_([a.id for a in joiners]))
    return list(session.scalars(query.order_by(SupportIntervention.created_at)))


def close_help_request(session: Session, actor: Actor, item_id: uuid.UUID) -> Saved:
    item = session.scalar(
        _help_requests().where(SupportIntervention.id == item_id).with_for_update()
    )
    if item is None:
        raise NotFoundError("That request was not found, or is already done.")
    item.status = InterventionStatus.COMPLETED
    audit.record(session, actor, "intervention", item.id, "complete")
    return Saved(id=item.id, status=item.status)


def acknowledge_note(session: Session, actor: Actor, note_id: uuid.UUID) -> Saved:
    assignment = own_assignment(session, actor)
    note = session.scalar(
        _shared_notes(assignment).where(HrManagerNote.id == note_id).with_for_update()
    )
    if note is None:
        raise NotFoundError("That note was not found.")
    if note.joiner_acknowledged_at is None:
        note.joiner_acknowledged_at = datetime.now(UTC)
        audit.record(session, actor, "hr_note", note.id, "acknowledge")
    return Saved(id=note.id, status="acknowledged")


def list_resources(
    session: Session, actor: Actor, limit: int, offset: int
) -> tuple[list[ResourceOut], Pagination]:
    """Company-wide material plus what belongs to the joiner's own role."""
    assignment = own_assignment(session, actor)
    query = select(Resource).where(
        or_(Resource.template_id.is_(None), Resource.template_id == assignment.template_id)
    )
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.scalars(
        query.order_by(Resource.kind, Resource.title, Resource.id).limit(limit).offset(offset)
    )
    page = Pagination(limit=limit, offset=offset, total=total)
    return [resource_out(r) for r in rows], page
