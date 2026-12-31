"""The review at the end of the 90 days: facts from the plan, and the manager's own opinion.

Nobody gets a score or a rank. A delay counts against the joiner only when nobody else could have
caused it. Stress is left out on purpose: private check-ins must never reach a manager.
"""

import uuid
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import InvalidRequestError
from app.core.settings import Settings
from app.models import (
    BuddyCall,
    BuddySlot,
    Department,
    JourneyReview,
    OnboardingAssignment,
    SupportIntervention,
    TaskInstance,
    User,
)
from app.models.enums import (
    CallStatus,
    InterventionStatus,
    InterventionType,
    TaskParty,
    TaskStatus,
)
from app.schemas.common import Pagination, Saved
from app.schemas.manager import NextReviewOut, ReviewIn, ReviewOut, ReviewsOut
from app.services import audit
from app.services.journey import assignment_details
from app.services.organisation import active_joiners
from app.services.progress import COMPANY, current_day, due_date_for, is_overdue, waiting_on
from app.services.team import REVIEW_DAY, managed, managed_joiner, manager_steps, review_is_open

_HANDED_IN = {TaskStatus.SUBMITTED, TaskStatus.COMPLETED}


def _over(query: Select[OnboardingAssignment], today: date) -> Select[OnboardingAssignment]:
    last = today - timedelta(days=REVIEW_DAY - 1)
    return query.where(OnboardingAssignment.joining_date <= last)


def _could_be_others(task: TaskInstance) -> bool:
    """They waited for a session, for something to be given, or for a second look at their work."""
    return (
        task.definition.needs_session
        or task.link_requested_at is not None
        or any(m["given_by"] != COMPANY for m in task.definition.materials)
        or task.rework_count > 0
    )


def _lateness(tasks: Sequence[TaskInstance], today: date, zone: ZoneInfo) -> Counter[str]:
    found: Counter[str] = Counter()
    for task in tasks:
        if task.status in _HANDED_IN:
            # The day the joiner handed it in, not the day someone got round to checking it.
            finished = task.submitted_at or task.completed_at
            if finished is None or finished.astimezone(zone).date() <= task.due_date:
                found["on_time"] += 1
            else:
                found["others" if _could_be_others(task) else "own"] += 1
        elif is_overdue(task, today):
            found["own" if waiting_on(task) == TaskParty.JOINER else "others"] += 1
    return found


def _one_on_ones(session: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    rows = session.execute(
        select(SupportIntervention.assignment_id, func.count())
        .where(
            SupportIntervention.assignment_id.in_(ids),
            SupportIntervention.type == InterventionType.ONE_ON_ONE,
            SupportIntervention.status == InterventionStatus.COMPLETED,
        )
        .group_by(SupportIntervention.assignment_id)
    )
    return {assignment_id: count for assignment_id, count in rows}


def _buddy_calls(session: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    rows = session.execute(
        select(BuddyCall.assignment_id, func.count())
        .join(BuddySlot, BuddySlot.id == BuddyCall.slot_id)
        .where(
            BuddyCall.assignment_id.in_(ids),
            BuddyCall.status == CallStatus.CONFIRMED,
            BuddySlot.ends_at <= datetime.now(UTC),
        )
        .group_by(BuddyCall.assignment_id)
    )
    return {assignment_id: count for assignment_id, count in rows}


def _rows(
    session: Session, joiners: Sequence[OnboardingAssignment], settings: Settings
) -> list[ReviewOut]:
    ids, today = [a.id for a in joiners], settings.today()
    zone = ZoneInfo(settings.app_timezone)
    talks, calls = _one_on_ones(session, ids), _buddy_calls(session, ids)
    reviews = {
        review.assignment_id: (review, author)
        for review, author in session.execute(
            select(JourneyReview, User.full_name)
            .join(User, User.id == JourneyReview.author_id)
            .where(JourneyReview.assignment_id.in_(ids))
        )
    }

    def one(assignment: OnboardingAssignment) -> ReviewOut:
        # Check-ins stay out: some are confidential, and one missing would give that away.
        steps = manager_steps(assignment)
        own = [t for t in steps if t.definition.responsible == TaskParty.JOINER]
        checked = [
            t for t in own if t.definition.requires_review and t.status == TaskStatus.COMPLETED
        ]
        training = [t for t in steps if t.definition.is_compliance]
        sessions = [t for t in own if t.definition.needs_session]
        late = _lateness(own, today, zone)
        review, author = reviews.get(assignment.id, (None, None))
        return ReviewOut(
            assignment_id=assignment.id,
            full_name=assignment.employee.full_name,
            designation=assignment.employee.designation,
            department=assignment.employee.department.name,
            manager_name=assignment.manager.full_name,
            current_day=current_day(assignment.joining_date, today),
            steps=len(own),
            done=sum(t.status in _HANDED_IN for t in own),
            on_time=late["on_time"],
            late_own=late["own"],
            late_others=late["others"],
            checked=len(checked),
            approved_first_time=sum(t.rework_count == 0 for t in checked),
            changes_asked=sum(t.rework_count for t in own),
            training=len(training),
            training_done=sum(t.status == TaskStatus.COMPLETED for t in training),
            sessions=len(sessions),
            sessions_attended=sum(t.status == TaskStatus.COMPLETED for t in sessions),
            sessions_missed=sum(t.missed_sessions for t in sessions),
            one_on_ones=talks.get(assignment.id, 0),
            buddy_calls=calls.get(assignment.id, 0),
            rating=review.rating if review else None,
            summary=review.summary if review else None,
            written_by=author,
            updated_at=review.updated_at if review else None,
        )

    return [one(a) for a in joiners]


def for_manager(session: Session, actor: Actor, settings: Settings) -> ReviewsOut:
    """Whoever still needs a review comes first. The order says nothing about the people."""
    today = settings.today()
    found = session.scalars(managed(actor).options(*assignment_details())).all()
    people = _rows(session, [a for a in found if review_is_open(a, today)], settings)
    ahead = min(
        (a for a in found if not review_is_open(a, today)),
        key=lambda a: a.joining_date,
        default=None,
    )
    return ReviewsOut(
        people=sorted(people, key=lambda p: (p.rating is not None, p.full_name.casefold())),
        next=NextReviewOut(
            full_name=ahead.employee.full_name,
            opens_on=due_date_for(ahead.joining_date, REVIEW_DAY),
        )
        if ahead
        else None,
    )


def for_hr(
    session: Session,
    actor: Actor,
    settings: Settings,
    department: str | None,
    limit: int,
    offset: int,
) -> tuple[list[ReviewOut], Pagination]:
    """By department and role. HR reads the manager's view and cannot change it."""
    query = _over(active_joiners(actor), settings.today())
    query = query.join(User, User.id == OnboardingAssignment.employee_id).join(
        Department, Department.id == User.department_id
    )
    if department:
        query = query.where(Department.name == department)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    joiners = session.scalars(
        query.options(*assignment_details())
        .order_by(Department.name, User.designation, User.full_name, OnboardingAssignment.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return _rows(session, joiners, settings), Pagination(limit=limit, offset=offset, total=total)


def write(
    session: Session, actor: Actor, assignment_id: uuid.UUID, body: ReviewIn, settings: Settings
) -> Saved:
    """Whoever manages the joiner now writes it, or corrects it later."""
    assignment = managed_joiner(session, actor, assignment_id, lock=True)
    if not review_is_open(assignment, settings.today()):
        raise InvalidRequestError(f"The review opens on Day {REVIEW_DAY}.")
    review = session.scalar(
        select(JourneyReview).where(JourneyReview.assignment_id == assignment.id)
    )
    before = {"rating": review.rating.value} if review else None
    if review is None:
        review = JourneyReview(assignment_id=assignment.id)
        session.add(review)
    review.author_id, review.updated_at = actor.id, datetime.now(UTC)
    review.rating, review.summary = body.rating, body.summary
    # The log says that it was written, never what it says.
    audit.record(
        session,
        actor,
        "assignment",
        assignment.id,
        "review",
        before=before,
        after={"rating": body.rating.value},
    )
    session.flush()
    return Saved(id=review.id, status="saved")
