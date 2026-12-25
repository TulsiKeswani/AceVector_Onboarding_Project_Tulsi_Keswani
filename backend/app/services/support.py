"""The joiner's support hub: people, support actions, shared notes and resources."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import NotFoundError
from app.models import (
    Escalation,
    HrManagerNote,
    OnboardingAssignment,
    Resource,
    SupportIntervention,
    User,
)
from app.models.enums import InterventionStatus
from app.schemas.common import Pagination, Saved
from app.schemas.joiner import (
    HrNoteOut,
    InterventionOut,
    PersonCardOut,
    ResourceOut,
    SupportOut,
)
from app.services import audit
from app.services.journey import own_assignment, resource_out, shared_feedback


def _card(user: User) -> PersonCardOut:
    return PersonCardOut(full_name=user.full_name, designation=user.designation, email=user.email)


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


def _private_messages(session: Session, assignment: OnboardingAssignment) -> list[Escalation]:
    """Private messages HR approved for this joiner."""
    query = select(Escalation).where(
        Escalation.assignment_id == assignment.id,
        Escalation.confidential,
        Escalation.sent_at.is_not(None),
    )
    return list(session.scalars(query))


def build_support(session: Session, actor: Actor) -> SupportOut:
    assignment = own_assignment(session, actor)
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
            id=m.id, body=m.message, created_at=m.sent_at, acknowledged=True, confidential=True
        )
        for m in _private_messages(session, assignment)
        if m.sent_at
    ]
    return SupportOut(
        manager=_card(assignment.manager),
        buddy=_card(assignment.buddy) if assignment.buddy else None,
        interventions=[intervention_out(i) for i in interventions],
        feedback=shared_feedback(session, assignment),
        hr_notes=sorted(notes, key=lambda n: n.created_at, reverse=True),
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
