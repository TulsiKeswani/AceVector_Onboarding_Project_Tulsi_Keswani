"""Buddy questions and calls, from both the joiner's and the buddy's side."""

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import Select, exists, select, true
from sqlalchemy.orm import Session

from app.core.access import Actor, can_view_task
from app.core.errors import ConflictError, InvalidRequestError, NotFoundError
from app.models import BuddyCall, BuddyQuestion, BuddySlot, Escalation, OnboardingAssignment
from app.models.enums import AssignmentStatus, CallStatus, EscalationStatus, TaskParty
from app.schemas.common import Saved
from app.schemas.joiner import (
    BuddyMessageOut,
    BuddyThreadOut,
    CallOut,
    MentoredJoinerOut,
    MentoringOut,
    QuestionOut,
    SlotIn,
    SlotOut,
)
from app.services import audit
from app.services.journey import assignment_details, own_assignment, task_out
from app.services.progress import current_day

ACTIVE_CALLS = (CallStatus.PENDING, CallStatus.CONFIRMED)
BOOKING_WINDOW = timedelta(days=30)
MAX_ROWS = 50


def _questions(
    session: Session, assignment_id: uuid.UUID, buddy_id: uuid.UUID | None = None
) -> list[QuestionOut]:
    """Pass `buddy_id` for a buddy's view, so they see only what was sent to them."""
    rows = session.scalars(
        select(BuddyQuestion)
        .where(
            BuddyQuestion.assignment_id == assignment_id,
            true() if buddy_id is None else BuddyQuestion.buddy_id == buddy_id,
        )
        .order_by(BuddyQuestion.created_at.desc())
        .limit(MAX_ROWS)
    )
    return [
        QuestionOut(id=q.id, question=q.question, answer=q.answer, created_at=q.created_at)
        for q in rows
    ]


def _calls(
    session: Session, assignment_id: uuid.UUID, buddy_id: uuid.UUID | None = None
) -> list[CallOut]:
    rows = session.execute(
        select(BuddyCall, BuddySlot)
        .join(BuddySlot, BuddySlot.id == BuddyCall.slot_id)
        .where(
            BuddyCall.assignment_id == assignment_id,
            BuddySlot.ends_at > datetime.now(UTC),
            true() if buddy_id is None else BuddySlot.buddy_id == buddy_id,
        )
        .order_by(BuddySlot.starts_at)
        .limit(MAX_ROWS)
    )
    return [
        CallOut(id=call.id, status=call.status, starts_at=slot.starts_at, ends_at=slot.ends_at)
        for call, slot in rows
    ]


def _free_slots(session: Session, buddy_id: uuid.UUID) -> list[SlotOut]:
    now = datetime.now(UTC)
    taken = exists().where(BuddyCall.slot_id == BuddySlot.id, BuddyCall.status.in_(ACTIVE_CALLS))
    rows = session.scalars(
        select(BuddySlot)
        .where(
            BuddySlot.buddy_id == buddy_id,
            BuddySlot.starts_at > now,
            BuddySlot.starts_at < now + BOOKING_WINDOW,
            ~taken,
        )
        .order_by(BuddySlot.starts_at)
        .limit(MAX_ROWS)
    )
    return [SlotOut(id=s.id, starts_at=s.starts_at, ends_at=s.ends_at) for s in rows]


def joiner_thread(session: Session, actor: Actor) -> BuddyThreadOut:
    assignment = own_assignment(session, actor)
    return BuddyThreadOut(
        questions=_questions(session, assignment.id),
        calls=_calls(session, assignment.id),
        open_slots=_free_slots(session, assignment.buddy_id) if assignment.buddy_id else [],
    )


def _own_buddy(assignment: OnboardingAssignment) -> uuid.UUID:
    if assignment.buddy_id is None:
        raise InvalidRequestError("You do not have a buddy yet. Please ask your manager.")
    return assignment.buddy_id


def ask(session: Session, actor: Actor, question: str) -> Saved:
    assignment = own_assignment(session, actor)
    buddy_id = _own_buddy(assignment)
    item = BuddyQuestion(assignment_id=assignment.id, buddy_id=buddy_id, question=question)
    session.add(item)
    session.flush()
    audit.record(session, actor, "buddy_question", item.id, "ask")
    return Saved(id=item.id, status="sent")


def book_call(session: Session, actor: Actor, slot_id: uuid.UUID) -> Saved:
    assignment = own_assignment(session, actor)
    buddy_id = _own_buddy(assignment)
    # Locking the joiner, then the slot, stops double booking on either side.
    session.execute(
        select(OnboardingAssignment.id)
        .where(OnboardingAssignment.id == assignment.id)
        .with_for_update()
    )
    session.execute(select(BuddySlot.id).where(BuddySlot.id == slot_id).with_for_update())
    if any(c.status in ACTIVE_CALLS for c in _calls(session, assignment.id)):
        raise ConflictError("You already have a call booked with your buddy.")
    if slot_id not in {s.id for s in _free_slots(session, buddy_id)}:
        raise ConflictError("That time is no longer free. Please choose another.")
    call = BuddyCall(assignment_id=assignment.id, slot_id=slot_id)
    session.add(call)
    session.flush()
    audit.record(session, actor, "buddy_call", call.id, "request")
    return Saved(id=call.id, status=call.status)


def _from_hr(
    session: Session, assignment_id: uuid.UUID, buddy_id: uuid.UUID
) -> list[BuddyMessageOut]:
    """Only what was sent to this person as the buddy. A later buddy does not see it."""
    rows = session.scalars(
        select(Escalation)
        .where(
            Escalation.assignment_id == assignment_id,
            Escalation.send_to == TaskParty.BUDDY,
            Escalation.sent_to == buddy_id,
            Escalation.status == EscalationStatus.SENT,
        )
        .order_by(Escalation.sent_at.desc())
        .limit(MAX_ROWS)
    )
    return [BuddyMessageOut(id=m.id, body=m.message, sent_at=m.sent_at) for m in rows if m.sent_at]


def _mentored(actor: Actor) -> Select[OnboardingAssignment]:
    return select(OnboardingAssignment).where(
        OnboardingAssignment.buddy_id == actor.id,
        OnboardingAssignment.status == AssignmentStatus.ACTIVE,
    )


def mentoring(session: Session, actor: Actor, today: date) -> MentoringOut:
    assignments = session.scalars(
        _mentored(actor).options(*assignment_details()).order_by(OnboardingAssignment.joining_date)
    ).all()
    return MentoringOut(
        joiners=[
            MentoredJoinerOut(
                assignment_id=a.id,
                full_name=a.employee.full_name,
                designation=a.employee.designation,
                current_day=current_day(a.joining_date, today),
                tasks=[
                    task_out(t, actor, today)
                    for t in sorted(a.tasks, key=lambda t: t.definition.position)
                    if can_view_task(actor, t)
                ],
                questions=_questions(session, a.id, actor.id),
                calls=_calls(session, a.id, actor.id),
                from_hr=_from_hr(session, a.id, actor.id),
            )
            for a in assignments
        ],
        slots=_free_slots(session, actor.id),
    )


def answer(session: Session, actor: Actor, question_id: uuid.UUID, text: str) -> Saved:
    item = session.scalar(
        select(BuddyQuestion)
        .where(
            BuddyQuestion.id == question_id,
            BuddyQuestion.buddy_id == actor.id,
            BuddyQuestion.assignment_id.in_(
                _mentored(actor).with_only_columns(OnboardingAssignment.id)
            ),
        )
        .with_for_update()
    )
    if item is None:
        raise NotFoundError("That question was not found.")
    item.answer, item.answered_at = text, datetime.now(UTC)
    audit.record(session, actor, "buddy_question", item.id, "answer")
    return Saved(id=item.id, status="answered")


CALL_CHANGES: dict[CallStatus, set[CallStatus]] = {
    CallStatus.PENDING: {CallStatus.CONFIRMED, CallStatus.DECLINED, CallStatus.RESCHEDULED},
    CallStatus.CONFIRMED: {CallStatus.DECLINED, CallStatus.RESCHEDULED},
}


def respond_to_call(
    session: Session, actor: Actor, call_id: uuid.UUID, status: CallStatus
) -> Saved:
    """Confirm, decline, or ask the joiner to choose another time (rescheduled)."""
    call = session.scalar(
        select(BuddyCall)
        .join(BuddySlot, BuddySlot.id == BuddyCall.slot_id)
        .where(BuddyCall.id == call_id, BuddySlot.buddy_id == actor.id)
        .with_for_update(of=BuddyCall)
    )
    if call is None:
        raise NotFoundError("That call was not found.")
    if status not in CALL_CHANGES.get(call.status, set()):
        raise ConflictError("This call has already been answered.")
    before = {"status": call.status.value}
    call.status, call.responded_at = status, datetime.now(UTC)
    after = {"status": status.value}
    audit.record(session, actor, "buddy_call", call.id, "respond", before=before, after=after)
    return Saved(id=call.id, status=status)


def add_slot(session: Session, actor: Actor, body: SlotIn) -> Saved:
    if session.scalar(_mentored(actor).with_only_columns(OnboardingAssignment.id).limit(1)) is None:
        raise NotFoundError("You are not a buddy for anyone right now.")
    now = datetime.now(UTC)
    ends_at = body.starts_at + timedelta(minutes=body.minutes)
    if not now < body.starts_at < now + BOOKING_WINDOW:
        raise InvalidRequestError("Choose a time in the next 30 days.")
    overlapping = select(BuddySlot.id).where(
        BuddySlot.buddy_id == actor.id,
        BuddySlot.starts_at < ends_at,
        BuddySlot.ends_at > body.starts_at,
    )
    if session.scalar(overlapping.limit(1)) is not None:
        raise ConflictError("You already offer a time that overlaps this one.")
    slot = BuddySlot(buddy_id=actor.id, starts_at=body.starts_at, ends_at=ends_at)
    session.add(slot)
    session.flush()
    audit.record(session, actor, "buddy_slot", slot.id, "add")
    return Saved(id=slot.id, status="open")


def remove_slot(session: Session, actor: Actor, slot_id: uuid.UUID) -> Saved:
    slot = session.scalar(
        select(BuddySlot)
        .where(BuddySlot.id == slot_id, BuddySlot.buddy_id == actor.id)
        .with_for_update()
    )
    if slot is None:
        raise NotFoundError("That time was not found.")
    if session.scalar(select(BuddyCall.id).where(BuddyCall.slot_id == slot.id).limit(1)):
        raise ConflictError("Someone has asked for this time, so it cannot be removed.")
    session.delete(slot)
    audit.record(session, actor, "buddy_slot", slot.id, "remove")
    return Saved(id=slot.id, status="removed")
