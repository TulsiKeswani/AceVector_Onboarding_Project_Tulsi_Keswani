"""What has arrived for a joiner that they have not looked at yet, newest first."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import NotFoundError
from app.models import BuddyCall, BuddyQuestion, HrCall, OnboardingAssignment, SharedItem
from app.models.enums import CallStatus, HrCallStatus, InterventionStatus, InterventionType
from app.schemas.joiner import NewItemOut, SeenSection
from app.services.journey import own_assignment
from app.services.shared import items_of
from app.services.support import support_of

_SUPPORT = {
    InterventionType.ONE_ON_ONE: "A one-to-one meeting was planned",
    InterventionType.RESOURCE: "Something to read",
    InterventionType.BUDDY_PAIRING: "Time with your buddy was planned",
    InterventionType.ESCALATION: "Your manager is getting you help",
}
_CALL = {
    CallStatus.CONFIRMED: "Your call is confirmed",
    CallStatus.DECLINED: "Your call was declined",
    CallStatus.RESCHEDULED: "Please choose another time for your call",
}


def whats_new(session: Session, actor: Actor) -> list[NewItemOut]:
    assignment = own_assignment(session, actor)
    news = [
        *_files(session, actor, assignment),
        *_manager_and_hr(session, assignment),
        *_buddy(session, assignment),
    ]
    return sorted(news, key=lambda n: n.created_at, reverse=True)


def _files(session: Session, actor: Actor, assignment: OnboardingAssignment) -> list[NewItemOut]:
    unopened = set(
        session.scalars(
            select(SharedItem.id).where(
                SharedItem.assignment_id == assignment.id, SharedItem.opened_at.is_(None)
            )
        )
    )
    return [
        NewItemOut(
            id=item.id,
            section="files",
            title=item.title,
            detail=f"For {item.task_title}" if item.task_title else "For your whole plan",
            created_at=item.created_at,
            task_id=item.task_id,
            shared=item,
        )
        for item in items_of(session, actor, assignment)
        if item.id in unopened
    ]


def _since(seen_at: datetime | None, when: datetime | None) -> bool:
    return when is not None and (seen_at is None or when > seen_at)


def _manager_and_hr(session: Session, assignment: OnboardingAssignment) -> list[NewItemOut]:
    support = support_of(session, assignment)
    news = [
        NewItemOut(
            id=item.id,
            section="manager",
            title=_SUPPORT[item.type],
            detail=item.message,
            created_at=item.created_at,
        )
        for item in support.interventions
        if item.status == InterventionStatus.OPEN
    ]
    news += [
        NewItemOut(
            id=item.id,
            section="manager",
            title=f"Feedback from {item.author_name}",
            detail=item.body,
            created_at=item.created_at,
            task_id=item.task_id,
        )
        for item in support.feedback
        if _since(assignment.manager_seen_at, item.created_at)
    ]
    news += [
        NewItemOut(
            id=note.id,
            section="hr",
            title="A message from HR",
            detail=note.body,
            created_at=note.created_at,
        )
        for note in support.hr_notes
        # A message from HR's queue has no “Got it” button, so opening the page is enough.
        if (
            _since(assignment.hr_seen_at, note.created_at)
            if note.from_queue
            else not note.acknowledged
        )
    ]
    news += [
        NewItemOut(
            id=message.id,
            section="hr",
            title="HR answered you",
            detail=message.reply,
            created_at=message.replied_at,
        )
        for message in support.hr_messages
        if message.reply and message.replied_at
        if _since(assignment.hr_seen_at, message.replied_at)
    ]
    return news + _hr_call(session, assignment)


def _hr_call(session: Session, assignment: OnboardingAssignment) -> list[NewItemOut]:
    """The latest call, if it is still ahead: planned, moved or cancelled."""
    call = session.scalar(
        select(HrCall)
        .where(HrCall.assignment_id == assignment.id, HrCall.starts_at > datetime.now(UTC))
        .order_by(HrCall.created_at.desc())
        .limit(1)
    )
    if call is None:
        return []
    when = call.changed_at or call.created_at
    if not _since(assignment.hr_seen_at, when):
        return []
    unseen = _since(assignment.hr_seen_at, call.created_at)
    if call.status == HrCallStatus.CANCELLED:
        if unseen:
            return []  # They never knew of it.
        title = "Your call with HR was cancelled"
    else:
        title = "HR planned a call with you" if unseen else "Your call with HR was changed"
    return [NewItemOut(id=call.id, section="hr", title=title, detail=call.topic, created_at=when)]


def _buddy(session: Session, assignment: OnboardingAssignment) -> list[NewItemOut]:
    seen_at = assignment.buddy_seen_at
    questions = session.scalars(
        select(BuddyQuestion).where(
            BuddyQuestion.assignment_id == assignment.id, BuddyQuestion.answered_at.is_not(None)
        )
    )
    news = [
        NewItemOut(
            id=q.id,
            section="buddy",
            title="Your buddy answered you",
            detail=q.answer or "",
            created_at=q.answered_at,
        )
        for q in questions
        if q.answered_at and _since(seen_at, q.answered_at)
    ]
    calls = session.scalars(
        select(BuddyCall).where(
            BuddyCall.assignment_id == assignment.id, BuddyCall.responded_at.is_not(None)
        )
    )
    news += [
        NewItemOut(
            id=c.id, section="buddy", title=_CALL[c.status], detail="", created_at=c.responded_at
        )
        for c in calls
        if c.responded_at and c.status in _CALL and _since(seen_at, c.responded_at)
    ]
    return news


def mark_seen(session: Session, actor: Actor, section: SeenSection) -> None:
    assignment = own_assignment(session, actor)
    setattr(assignment, f"{section}_seen_at", datetime.now(UTC))


def mark_opened(session: Session, actor: Actor, item_id: uuid.UUID) -> None:
    """Only the joiner's own opening counts. The first time is kept."""
    assignment = own_assignment(session, actor)
    item = session.scalar(
        select(SharedItem).where(
            SharedItem.id == item_id, SharedItem.assignment_id == assignment.id
        )
    )
    if item is None:
        raise NotFoundError("This was removed.")
    if item.opened_at is None:
        item.opened_at = datetime.now(UTC)
