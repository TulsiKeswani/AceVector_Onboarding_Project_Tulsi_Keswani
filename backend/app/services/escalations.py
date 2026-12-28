"""HR's queue: rules notice a problem and prepare a message, and a person decides what happens.

Confidential items are about something the joiner hid from their manager. Their message goes to
the joiner, and nothing here ever passes them to a manager or to an AI service.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import ColumnElement, Select, func, select
from sqlalchemy.orm import Session, joinedload

from app.core.access import Actor
from app.core.errors import ConflictError, NotFoundError
from app.core.settings import Settings
from app.models import (
    Escalation,
    HrManagerNote,
    OnboardingAssignment,
    PulseSurvey,
    TaskInstance,
    User,
)
from app.models.enums import (
    EscalationKind,
    EscalationStatus,
    ReadinessBand,
    SurveyVisibility,
    TaskParty,
    TaskStatus,
)
from app.schemas.common import Pagination, Saved
from app.schemas.hr import ConfidentialAnswerOut, EscalationIn, EscalationOut, PrivateMessageOut
from app.services import audit
from app.services.journey import assignment_details
from app.services.meetings import planned_hr_calls
from app.services.organisation import Joiners, hr_readiness, one_joiner
from app.services.progress import is_overdue, waiting_on
from app.services.team import manager_steps

LOW_RATING = 2
OPEN = (EscalationStatus.PENDING, EscalationStatus.SENT)
READABLE_BY_HR = (SurveyVisibility.SHARE_WITH_HR, SurveyVisibility.HR_CONFIDENTIAL)
_SYNC_LOCK = 91_2026
_SHOWN_STEPS = 3
_OWNER = {
    TaskParty.JOINER: "them",
    TaskParty.MANAGER: "you",
    TaskParty.BUDDY: "their buddy",
    TaskParty.HR: "the HR team",
    TaskParty.IT: "IT support",
}


def _titles(tasks: Sequence[TaskInstance]) -> str:
    names = [t.definition.title for t in tasks[:_SHOWN_STEPS]]
    more = len(tasks) - len(names)
    return ", ".join(names) + (f" and {more} more" if more else "")


def late_steps(assignment: OnboardingAssignment, today: date) -> list[TaskInstance]:
    """What a manager may be told about. A missing check-in is left out, as HR follows it up."""
    late = [t for t in manager_steps(assignment) if is_overdue(t, today)]
    return sorted(late, key=lambda t: (not t.definition.is_compliance, t.due_date))


def words_for(assignment: OnboardingAssignment, late: Sequence[TaskInstance]) -> tuple[str, str]:
    """The reason and the message, written by rules from the late steps."""
    first = assignment.employee.full_name.split()[0]
    training = [t for t in late if t.definition.is_compliance]
    if training:
        titles = _titles(training)
        return (
            f"Mandatory training overdue: {titles}",
            f"{titles} is mandatory and overdue for {first}. "
            "Please help them set aside time for it this week.",
        )
    if late:
        steps = "; ".join(
            f"{t.definition.title} is waiting on {_OWNER[owner]}"
            for t in late[:_SHOWN_STEPS]
            if (owner := waiting_on(t))
        )
        return (
            f"Steps overdue: {_titles(late)}",
            f"{first}'s onboarding has late steps. {steps}. "
            "Please look at these this week and tell us if you need help from HR.",
        )
    return (
        "HR would like an update",
        f"Could you share a short update on how {first}'s onboarding is going?",
    )


def _about_check_in(assignment: OnboardingAssignment, survey: PulseSurvey) -> tuple[str, str]:
    first, day = assignment.employee.full_name.split()[0], survey.checkpoint_day
    if survey.visibility == SurveyVisibility.HR_CONFIDENTIAL:
        return (
            f"Day {day} check-in was low and sent to HR in confidence",
            f"Hello {first}, thank you for being open in your Day {day} check-in. Only HR can "
            "see it, and your manager has not been told. We would like to talk with you "
            "privately. Please tell us a time that suits you.",
        )
    return (
        f"Day {day} check-in score: {survey.rating}/5",
        f"{first} rated their Day {day} check-in {survey.rating} out of 5 and shared it with HR. "
        "Please talk with them this week and tell us what would help.",
    )


# Keeping the queue up to date


@dataclass
class _Changes:
    overdue: list[TaskInstance] = field(default_factory=list)
    add: list[Escalation] = field(default_factory=list)
    settle: list[Escalation] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.overdue or self.add or self.settle)


def _find_changes(session: Session, joiners: Joiners, settings: Settings) -> _Changes:
    changes, now, today = _Changes(), datetime.now(UTC), settings.today()
    items: dict[uuid.UUID, list[Escalation]] = {}
    ids = [a.id for a in joiners]
    for item in session.scalars(select(Escalation).where(Escalation.assignment_id.in_(ids))):
        items.setdefault(item.assignment_id, []).append(item)

    for a in joiners:
        known = items.get(a.id, [])
        late = late_steps(a, today)
        changes.overdue += [
            t for t in a.tasks if is_overdue(t, today) and t.overdue_logged_for != t.due_date
        ]

        calm = hr_readiness(a, settings).band == ReadinessBand.ON_TRACK
        groups = {
            EscalationKind.COMPLIANCE_OVERDUE: [t for t in late if t.definition.is_compliance],
            EscalationKind.WORK_OVERDUE: []
            if calm
            else [t for t in late if not t.definition.is_compliance],
        }
        done = {str(t.id) for t in a.tasks if t.status == TaskStatus.COMPLETED}
        for kind, tasks in groups.items():
            same = [i for i in known if i.kind == kind]
            is_open = [i for i in same if i.status in OPEN]
            finished = [i for i in is_open if i.task_ids and set(i.task_ids) <= done]
            changes.settle += finished
            # Something HR already decided on does not come back unless a new step is late.
            decided = {x for i in same if i.decided_by is not None for x in i.task_ids}
            new = [t for t in tasks if str(t.id) not in decided]
            if new and len(finished) == len(is_open):
                reason, message = words_for(a, new)
                changes.add.append(
                    Escalation(
                        assignment_id=a.id,
                        kind=kind,
                        reason=reason,
                        message=message,
                        task_ids=[str(t.id) for t in new],
                        source="fallback",
                        updated_at=now,
                    )
                )

        seen = {i.survey_id for i in known}
        for survey in a.surveys:
            readable = survey.visibility in READABLE_BY_HR
            if survey.rating <= LOW_RATING and readable and survey.id not in seen:
                reason, message = _about_check_in(a, survey)
                changes.add.append(
                    Escalation(
                        assignment_id=a.id,
                        kind=EscalationKind.LOW_CHECK_IN,
                        survey_id=survey.id,
                        confidential=survey.visibility == SurveyVisibility.HR_CONFIDENTIAL,
                        reason=reason,
                        message=message,
                        task_ids=[],
                        source="fallback",
                        updated_at=now,
                    )
                )
    return changes


def sync(session: Session, joiners: Joiners, settings: Settings) -> bool:
    """Days pass without anyone changing a task, so this runs when HR looks.

    Safe to repeat: it writes only when something is new, and says whether it did.
    """
    if not _find_changes(session, joiners, settings):
        return False
    # Two HR people looking at once take turns, and the second one finds nothing left to do.
    session.execute(select(func.pg_advisory_xact_lock(_SYNC_LOCK)))
    session.expire_all()
    ids = [a.id for a in joiners]
    fresh = session.scalars(
        select(OnboardingAssignment)
        .where(OnboardingAssignment.id.in_(ids))
        .options(*assignment_details())
        .execution_options(populate_existing=True)
    ).all()
    changes = _find_changes(session, fresh, settings)
    for task in changes.overdue:
        task.overdue_logged_for = task.due_date
        after = {"due_date": task.due_date.isoformat()}
        audit.record(session, None, "task", task.id, "became_overdue", after=after)
    for item in changes.settle:
        item.status, item.updated_at = EscalationStatus.RESOLVED, datetime.now(UTC)
        item.resolution = "The late steps are finished."
        audit.record(session, None, "escalation", item.id, "resolve")
    session.flush()
    session.add_all(changes.add)
    session.flush()
    for item in changes.add:
        audit.record(session, None, "escalation", item.id, "open", after={"kind": item.kind.value})
    session.commit()
    return True


# Reading


_URGENT_FIRST: tuple[ColumnElement[Any], ...] = (
    Escalation.confidential.desc(),
    (Escalation.kind == EscalationKind.WORK_OVERDUE),
    Escalation.created_at.asc(),
    Escalation.id.asc(),
)


def _visible(actor: Actor) -> Select[Escalation]:
    """Nobody gets HR powers over their own onboarding."""
    return (
        select(Escalation)
        .join(OnboardingAssignment, OnboardingAssignment.id == Escalation.assignment_id)
        .where(OnboardingAssignment.employee_id != actor.id)
    )


def _out(session: Session, items: Sequence[Escalation]) -> list[EscalationOut]:
    ids = {i.assignment_id for i in items}
    joiners = {
        a.id: a
        for a in session.scalars(
            select(OnboardingAssignment)
            .where(OnboardingAssignment.id.in_(ids))
            .options(
                joinedload(OnboardingAssignment.employee).joinedload(User.department),
                joinedload(OnboardingAssignment.manager),
            )
        )
    }
    task_ids = {uuid.UUID(x) for i in items for x in i.task_ids}
    titles = {
        str(t.id): t.definition.title
        for t in session.scalars(
            select(TaskInstance)
            .where(TaskInstance.id.in_(task_ids))
            .options(joinedload(TaskInstance.definition))
        )
    }
    calls = planned_hr_calls(session, ids)
    staff = {x for i in items for x in (i.decided_by, i.sent_by) if x}
    people = {u.id: u.full_name for u in session.scalars(select(User).where(User.id.in_(staff)))}
    high = {
        EscalationKind.COMPLIANCE_OVERDUE,
        EscalationKind.LOW_CHECK_IN,
        EscalationKind.JOINER_MESSAGE,
    }
    return [
        EscalationOut(
            id=i.id,
            assignment_id=i.assignment_id,
            joiner_name=joiners[i.assignment_id].employee.full_name,
            department=joiners[i.assignment_id].employee.department.name,
            manager_name=joiners[i.assignment_id].manager.full_name,
            kind=i.kind,
            status=i.status,
            severity="high" if i.kind in high else "medium",
            confidential=i.confidential,
            send_to="joiner" if i.confidential else "manager",
            reason=i.reason,
            message=i.message,
            tasks=[titles[x] for x in i.task_ids if x in titles],
            survey_id=i.survey_id,
            source=i.source,
            created_at=i.created_at,
            updated_at=i.updated_at,
            sent_at=i.sent_at,
            sent_by=people.get(i.sent_by) if i.sent_by else None,
            decided_by=people.get(i.decided_by) if i.decided_by else None,
            decided_at=i.decided_at,
            resolution=i.resolution,
            call=calls.get(i.assignment_id),
        )
        for i in items
    ]


def list_queue(
    session: Session,
    actor: Actor,
    status: EscalationStatus,
    kind: EscalationKind | None,
    limit: int,
    offset: int,
) -> tuple[list[EscalationOut], Pagination]:
    """Confidential and mandatory items first, then the oldest."""
    query = _visible(actor).where(Escalation.status == status)
    if kind is not None:
        query = query.where(Escalation.kind == kind)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    order = _URGENT_FIRST
    if status != EscalationStatus.PENDING:
        order = (Escalation.updated_at.desc(), Escalation.id.asc())
    items = session.scalars(query.order_by(*order).limit(limit).offset(offset)).all()
    return _out(session, items), Pagination(limit=limit, offset=offset, total=total)


def everything(session: Session, actor: Actor) -> list[EscalationOut]:
    """All that is still open, however many there are, in the order of the queue."""
    query = _visible(actor).where(Escalation.status.in_(OPEN)).order_by(*_URGENT_FIRST)
    return _out(session, session.scalars(query).all())


def for_joiner(session: Session, assignment: OnboardingAssignment) -> list[EscalationOut]:
    items = session.scalars(
        select(Escalation)
        .where(Escalation.assignment_id == assignment.id)
        .order_by(Escalation.created_at.desc())
    ).all()
    return _out(session, items)


def count_open(session: Session, joiners: Joiners) -> tuple[int, int]:
    """Items waiting for a decision, and open items about a low check-in."""
    ids = [a.id for a in joiners]
    query = select(func.count()).where(Escalation.assignment_id.in_(ids))
    pending = session.scalar(query.where(Escalation.status == EscalationStatus.PENDING))
    pulse = session.scalar(
        query.where(Escalation.status.in_(OPEN), Escalation.kind == EscalationKind.LOW_CHECK_IN)
    )
    return pending or 0, pulse or 0


def open_confidential(
    session: Session, actor: Actor, assignment_id: uuid.UUID, survey_id: uuid.UUID
) -> ConfidentialAnswerOut:
    """Show one confidential answer to HR, and record who looked."""
    assignment = one_joiner(session, actor, assignment_id)
    survey = next((s for s in assignment.surveys if s.id == survey_id), None)
    # The same answer for "missing" and "private", so a private one is not confirmed.
    if survey is None or survey.visibility != SurveyVisibility.HR_CONFIDENTIAL:
        raise NotFoundError("That confidential check-in was not found.")
    answer = ConfidentialAnswerOut(
        checkpoint_day=survey.checkpoint_day,
        rating=survey.rating,
        blocker_tag=survey.blocker_tag,
        comment=survey.comment,
    )
    audit.record(session, actor, "survey", survey.id, "CONFIDENTIAL_VIEWED_BY_HR")
    session.commit()
    return answer


def open_message(session: Session, actor: Actor, item_id: uuid.UUID) -> PrivateMessageOut:
    """Show a joiner's private message to HR, and record who looked."""
    item = one_item(session, actor, item_id)
    if item.joiner_message is None:
        raise NotFoundError("That message was not found.")
    found = PrivateMessageOut(body=item.joiner_message)
    audit.record(session, actor, "escalation", item.id, "CONFIDENTIAL_VIEWED_BY_HR")
    session.commit()
    return found


# HR's decisions


def one_item(
    session: Session, actor: Actor, item_id: uuid.UUID, *, lock: bool = False
) -> Escalation:
    query = _visible(actor).where(Escalation.id == item_id)
    if lock:
        query = query.with_for_update(of=Escalation).execution_options(populate_existing=True)
    item = session.scalar(query)
    if item is None:
        raise NotFoundError("That item was not found.")
    return item


def _decide(
    session: Session, actor: Actor, item: Escalation, status: EscalationStatus, action: str
) -> Saved:
    before, now = {"status": item.status.value}, datetime.now(UTC)
    item.status, item.updated_at = status, now
    item.decided_by, item.decided_at = actor.id, now
    after = {"status": status.value}
    # What was written stays out of the audit log, as it may hold private details.
    audit.record(session, actor, "escalation", item.id, action, before=before, after=after)
    session.flush()
    return Saved(id=item.id, status=status)


def raise_item(
    session: Session, actor: Actor, assignment_id: uuid.UUID, body: EscalationIn
) -> Saved:
    assignment = one_joiner(session, actor, assignment_id)
    item = Escalation(
        assignment_id=assignment.id,
        kind=EscalationKind.RAISED_BY_HR,
        reason=body.reason,
        message=body.message,
        task_ids=[],
        source="hr",
        updated_at=datetime.now(UTC),
    )
    session.add(item)
    session.flush()
    audit.record(session, actor, "escalation", item.id, "open", after={"kind": item.kind.value})
    return Saved(id=item.id, status=item.status)


def _still_pending(item: Escalation) -> None:
    if item.status != EscalationStatus.PENDING:
        raise ConflictError("Someone has already decided on this. Please refresh.")


def edit(session: Session, actor: Actor, item_id: uuid.UUID, message: str) -> Saved:
    item = one_item(session, actor, item_id, lock=True)
    _still_pending(item)
    item.message, item.source, item.updated_at = message, "hr", datetime.now(UTC)
    audit.record(session, actor, "escalation", item.id, "edit")
    return Saved(id=item.id, status=item.status)


def approve(session: Session, actor: Actor, item_id: uuid.UUID, message: str) -> Saved:
    """Send the message HR has just read: to the manager, or privately to the joiner."""
    item = one_item(session, actor, item_id, lock=True)
    _still_pending(item)
    if message != item.message:
        item.message, item.source = message, "hr"
    item.sent_at, item.sent_by = datetime.now(UTC), actor.id
    if not item.confidential:
        assignment = session.get_one(OnboardingAssignment, item.assignment_id)
        note = HrManagerNote(
            author_id=actor.id,
            manager_id=assignment.manager_id,
            assignment_id=assignment.id,
            body=message,
        )
        session.add(note)
        session.flush()
        item.note_id = note.id
    return _decide(session, actor, item, EscalationStatus.SENT, "approve")


def resolve(session: Session, actor: Actor, item_id: uuid.UUID, note: str) -> Saved:
    item = one_item(session, actor, item_id, lock=True)
    if item.status not in OPEN:
        raise ConflictError("This is already closed. Please refresh.")
    item.resolution = note
    action = "CONFIDENTIAL_RESOLVED" if item.confidential else "resolve"
    return _decide(session, actor, item, EscalationStatus.RESOLVED, action)


def dismiss(session: Session, actor: Actor, item_id: uuid.UUID, note: str) -> Saved:
    item = one_item(session, actor, item_id, lock=True)
    _still_pending(item)
    item.resolution = note
    return _decide(session, actor, item, EscalationStatus.DISMISSED, "dismiss")
