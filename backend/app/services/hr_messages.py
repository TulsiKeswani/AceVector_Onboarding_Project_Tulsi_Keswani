"""HR's To do page: one message for each person, whatever it is about, and what became of it.

Rules find many reasons to write to someone. HR reads them as one card, with one text about each
joiner. Confidential items are never part of it: each has its own card, which only HR sees.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import func, or_, select, tuple_
from sqlalchemy.orm import Session, aliased

from app.core.access import Actor
from app.core.errors import ConflictError, InvalidRequestError, NotFoundError
from app.models import Escalation, HrManagerNote, OnboardingAssignment, User
from app.models.enums import EscalationKind, EscalationStatus, TaskParty
from app.schemas.common import Pagination, Saved
from app.schemas.hr import (
    MessageCardOut,
    MessagePartOut,
    MessagesDismissIn,
    MessagesSendIn,
    SentMessageOut,
)
from app.services import escalations
from app.services.delays import owner_name
from app.services.organisation import Joiners
from app.services.progress import waiting_on

MAX_LENGTH = 2000
# Late steps lead the message, and the first item keeps the record of all of them.
_ORDER = [
    EscalationKind.COMPLIANCE_OVERDUE,
    EscalationKind.WORK_OVERDUE,
    EscalationKind.RAISED_BY_HR,
    EscalationKind.LOW_CHECK_IN,
    EscalationKind.NO_BUDDY,
    EscalationKind.ALERT_UNANSWERED,
]
_REMINDERS = (EscalationKind.NO_BUDDY, EscalationKind.ALERT_UNANSWERED)


def _in_order(items: Sequence[Escalation]) -> list[Escalation]:
    return sorted(items, key=lambda i: (_ORDER.index(i.kind), i.created_at, i.id))


def _written(item: Escalation) -> bool:
    """Words that stay as they are: HR's own, and those about a check-in."""
    return item.source != "fallback" or item.kind == EscalationKind.LOW_CHECK_IN


def one_text(
    assignment: OnboardingAssignment, items: Sequence[Escalation], party: TaskParty
) -> str:
    """Everything one person has to know about one joiner, without saying anything twice."""
    if len(items) == 1 and (_written(items[0]) or not items[0].task_ids):
        return items[0].message
    written = [i for i in items if _written(i)]
    said = {x for i in written for x in i.task_ids}
    asked = {x for i in items for x in i.task_ids} - said
    late = sorted(
        (t for t in assignment.tasks if str(t.id) in asked and waiting_on(t) == party),
        key=lambda t: (not t.definition.is_compliance, t.due_date, t.definition.position),
    )
    by_rules = [escalations.words_for(assignment, late, party)[1]] if late else []
    by_rules += [i.message for i in items if i.kind in _REMINDERS and not _written(i)]
    # A list ends with a line of its own, so what follows starts a new paragraph.
    rules = ("\n\n" if any("\n" in text for text in by_rules) else " ").join(by_rules)
    text = "\n\n".join(filter(None, [*dict.fromkeys(i.message for i in written), rules]))
    return text or items[0].message


def _part(assignment: OnboardingAssignment, items: Sequence[Escalation]) -> MessagePartOut:
    first = items[0]
    kinds = {i.kind for i in items}
    return MessagePartOut(
        assignment_id=assignment.id,
        joiner_name=assignment.employee.full_name,
        department=assignment.employee.department.name,
        send_to=first.send_to,
        item_ids=[i.id for i in items],
        message=one_text(assignment, items, first.send_to),
        # AI may only word work that is late. It never sees check-ins.
        can_use_ai=not kinds & {EscalationKind.LOW_CHECK_IN, *_REMINDERS}
        and bool(escalations.waits_on_any(assignment, items)),
    )


def _parts(assignment: OnboardingAssignment, items: Sequence[Escalation]) -> list[MessagePartOut]:
    """One text for each reader. A check-in stays apart, so it is never mixed with late work."""
    groups: dict[tuple[TaskParty, uuid.UUID | None], list[Escalation]] = {}
    for item in _in_order(items):
        groups.setdefault((item.send_to, item.survey_id), []).append(item)
    found = []
    for group in groups.values():
        part = _part(assignment, group)
        # Two long texts by HR may not fit in one message.
        found += (
            [part] if len(part.message) <= MAX_LENGTH else [_part(assignment, [i]) for i in group]
        )
    return found


def cards(session: Session, joiners: Joiners) -> list[MessageCardOut]:
    """One card for each person HR has to write to. Urgent ones first, then the longest wait."""
    by_id = {a.id: a for a in joiners}
    waiting: dict[uuid.UUID, list[Escalation]] = {}
    for item in session.scalars(
        select(Escalation)
        .where(
            Escalation.assignment_id.in_(by_id),
            Escalation.status == EscalationStatus.PENDING,
            Escalation.confidential.is_(False),
        )
        .order_by(Escalation.created_at, Escalation.id)
    ):
        waiting.setdefault(item.assignment_id, []).append(item)

    found: dict[uuid.UUID, MessageCardOut] = {}
    since: dict[uuid.UUID, datetime] = {}
    for assignment_id, items in waiting.items():
        assignment = by_id[assignment_id]
        urgent = {i.id for i in items if escalations.is_urgent(i, assignment)}
        started = {i.id: i.created_at for i in items}
        for part in _parts(assignment, items):
            receiver = escalations.person_for(assignment, part.send_to)
            # A draft to a buddy who was removed can still be read, and dismissed.
            key = receiver or part.item_ids[0]
            card = found.setdefault(
                key,
                MessageCardOut(
                    receiver_id=receiver,
                    receiver_name=owner_name(part.send_to, assignment),
                    urgent=False,
                    parts=[],
                ),
            )
            card.parts.append(part)
            card.urgent = card.urgent or bool(urgent & set(part.item_ids))
            oldest = min(started[x] for x in part.item_ids)
            since[key] = min(since.get(key, oldest), oldest)
    for card in found.values():
        card.parts.sort(key=lambda p: p.joiner_name)
    ordered = sorted(found, key=lambda k: (not found[k].urgent, since[k], found[k].receiver_name))
    return [found[k] for k in ordered]


def _locked(
    session: Session, actor: Actor, ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, Escalation]:
    """Locked in one order, so two HR people pressing at once cannot block each other."""
    if len(set(ids)) != len(ids):
        raise InvalidRequestError("The same item is there twice.")
    items = session.scalars(
        escalations.visible(actor)
        .where(Escalation.id.in_(ids))
        .order_by(Escalation.id)
        .with_for_update(of=Escalation)
        .execution_options(populate_existing=True)
    ).all()
    if len(items) != len(ids):
        raise NotFoundError("That item was not found.")
    for item in items:
        escalations.still_pending(item)
        if item.confidential:
            raise InvalidRequestError("A confidential item has to be answered by itself.")
    return {i.id: i for i in items}


def _reader(session: Session, item: Escalation, expected: uuid.UUID) -> OnboardingAssignment:
    assignment = session.get_one(OnboardingAssignment, item.assignment_id)
    if escalations.receiver_of(assignment, item) != expected:
        raise ConflictError(
            f"{assignment.employee.full_name} now has someone else for this. Please refresh."
        )
    return assignment


def send(session: Session, actor: Actor, body: MessagesSendIn) -> Saved:
    """Sends all that HR has just read to one person. Either everything goes, or nothing does."""
    found = _locked(session, actor, [x for part in body.parts for x in part.item_ids])
    now, sent = datetime.now(UTC), []
    for part in body.parts:
        items = _in_order([found[x] for x in part.item_ids])
        if len({(i.assignment_id, i.send_to, i.survey_id) for i in items}) != 1:
            raise InvalidRequestError("One message can only be about one joiner.")
        for item in items:
            assignment = _reader(session, item, body.receiver_id)
        first = items[0]
        by_rules = all(i.source == "fallback" for i in items)
        same = part.message == one_text(assignment, items, first.send_to)
        source = "fallback" if by_rules and same else "hr"
        # A buddy to choose or an alert to answer has an outcome of its own, so each stays open.
        joined = [i for i in items[1:] if i.kind not in _REMINDERS]
        first.task_ids = list(dict.fromkeys(x for i in [first, *joined] for x in i.task_ids))
        first.reason = "; ".join(dict.fromkeys(i.reason for i in [first, *joined]))[:500]
        for item in joined:
            item.resolution = "Sent together with another message."
            escalations.decide(session, actor, item, EscalationStatus.RESOLVED, "resolve")
        kept = [i for i in items if i not in joined]
        for item in kept:
            item.message, item.source = part.message, source
        escalations.mark_sent(session, actor, kept, body.receiver_id, now)
        sent.append(first)
    return Saved(id=sent[0].id, status=EscalationStatus.SENT)


def dismiss(session: Session, actor: Actor, body: MessagesDismissIn) -> Saved:
    found = _locked(session, actor, body.item_ids)
    for item in found.values():
        item.resolution = body.note
        escalations.decide(session, actor, item, EscalationStatus.DISMISSED, "dismiss")
    return Saved(id=body.item_ids[0], status=EscalationStatus.DISMISSED)


def sent(
    session: Session, actor: Actor, limit: int, offset: int
) -> tuple[list[SentMessageOut], Pagination]:
    """What went out. Messages that still need an outcome come first, then the newest."""
    joiner, sender, reader, other = aliased(User), aliased(User), aliased(User), aliased(Escalation)
    closed = Escalation.status != EscalationStatus.SENT
    # A message with several outcomes is shown once, as the one that is still open.
    twin = (
        select(other.id)
        .where(
            other.note_id == Escalation.note_id,
            tuple_(other.status != EscalationStatus.SENT, other.id) < tuple_(closed, Escalation.id),
        )
        .exists()
    )
    queue = (
        select(Escalation, OnboardingAssignment, joiner, sender, reader, HrManagerNote)
        .join(OnboardingAssignment, OnboardingAssignment.id == Escalation.assignment_id)
        .join(joiner, joiner.id == OnboardingAssignment.employee_id)
        .join(reader, reader.id == Escalation.sent_to)
        .outerjoin(sender, sender.id == Escalation.sent_by)
        .outerjoin(HrManagerNote, HrManagerNote.id == Escalation.note_id)
        .where(
            Escalation.sent_at.is_not(None),
            OnboardingAssignment.employee_id != actor.id,
            ~twin,
        )
    )
    # What HR wrote to a manager directly has no outcome to follow.
    notes = (
        select(HrManagerNote, joiner, sender, reader)
        .outerjoin(OnboardingAssignment, OnboardingAssignment.id == HrManagerNote.assignment_id)
        .outerjoin(joiner, joiner.id == OnboardingAssignment.employee_id)
        .join(sender, sender.id == HrManagerNote.author_id)
        .join(reader, reader.id == HrManagerNote.manager_id)
        .where(
            HrManagerNote.id.not_in(
                select(Escalation.note_id).where(Escalation.note_id.is_not(None))
            ),
            or_(joiner.id.is_(None), joiner.id != actor.id),
        )
    )
    total = sum(
        session.scalar(select(func.count()).select_from(q.with_only_columns(c).subquery())) or 0
        for q, c in ((queue, Escalation.id), (notes, HrManagerNote.id))
    )
    top = limit + offset
    found: list[SentMessageOut] = []
    for item, assignment, about, by, to, note in session.execute(
        queue.order_by(closed, Escalation.sent_at.desc(), Escalation.id).limit(top)
    ):
        read = None
        if note is not None:
            read = note.manager_read_at is not None
        elif item.send_to == TaskParty.JOINER:
            seen = assignment.hr_seen_at
            read = seen is not None and seen >= item.sent_at
        found.append(
            SentMessageOut(
                id=item.id,
                status=item.status,
                receiver_name=to.full_name,
                joiner_name=about.full_name,
                assignment_id=assignment.id,
                message=item.message,
                confidential=item.confidential,
                shared_with_joiner=False,
                sent_at=item.sent_at,
                sent_by=by.full_name if by else None,
                read=read,
                resolution=item.resolution,
            )
        )
    for note, about, by, to in session.execute(
        notes.order_by(HrManagerNote.created_at.desc(), HrManagerNote.id).limit(top)
    ):
        found.append(
            SentMessageOut(
                id=note.id,
                status=None,
                receiver_name=to.full_name,
                joiner_name=about.full_name if about else None,
                assignment_id=note.assignment_id,
                message=note.body,
                confidential=False,
                shared_with_joiner=note.shared_with_joiner,
                sent_at=note.created_at,
                sent_by=by.full_name,
                read=note.manager_read_at is not None,
                resolution=None,
            )
        )
    found.sort(key=lambda m: (m.status != EscalationStatus.SENT, -m.sent_at.timestamp(), str(m.id)))
    return found[offset:top], Pagination(limit=limit, offset=offset, total=total)
