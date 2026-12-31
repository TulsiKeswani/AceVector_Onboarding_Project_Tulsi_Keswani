"""HR's queue: rules notice a problem and prepare a message, and a person decides what happens.

A message about late steps goes only to the person those steps wait on, and names only those.

Confidential items are about something the joiner hid from their manager. Their message goes to
the joiner, and nothing here ever passes them to a manager or to an AI service.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from itertools import product
from typing import Any

from sqlalchemy import ColumnElement, Select, func, select
from sqlalchemy.orm import Session, joinedload

from app.core.access import Actor
from app.core.errors import ConflictError, InvalidRequestError, NotFoundError
from app.core.settings import Settings
from app.models import (
    Escalation,
    HrManagerNote,
    OnboardingAssignment,
    PulseSurvey,
    RiskAlert,
    TaskInstance,
    User,
)
from app.models.enums import (
    AssignmentStatus,
    DelayCause,
    EscalationKind,
    EscalationStatus,
    ReadinessBand,
    SurveyVisibility,
    TaskParty,
)
from app.schemas.common import Pagination, Saved
from app.schemas.hr import (
    ConfidentialAnswerOut,
    EscalationIn,
    EscalationOut,
    LateStepOut,
    PrivateMessageOut,
    RecipientOut,
)
from app.services import audit
from app.services.delays import cause_of, owner_name
from app.services.journey import assignment_details
from app.services.meetings import planned_hr_calls
from app.services.organisation import Joiners, hr_readiness, one_joiner, unanswered_alerts
from app.services.progress import is_overdue, waiting_on
from app.services.team import manager_steps

LOW_RATING = 2
OPEN = (EscalationStatus.PENDING, EscalationStatus.SENT)
READABLE_BY_HR = (SurveyVisibility.SHARE_WITH_HR, SurveyVisibility.HR_CONFIDENTIAL)
_SYNC_LOCK = 91_2026
_SHOWN_STEPS = 3
# Who can be written to. HR's own steps, and IT's, which HR looks after, are HR's work to do.
REACHABLE = (TaskParty.JOINER, TaskParty.MANAGER, TaskParty.BUDDY)


def _titles(tasks: Sequence[TaskInstance]) -> str:
    names = [t.definition.title for t in tasks[:_SHOWN_STEPS]]
    if more := len(tasks) - len(names):
        names.append(f"{more} more")
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def late_steps(assignment: OnboardingAssignment, today: date) -> list[TaskInstance]:
    """Mandatory training first. A missing check-in is left out, as HR follows it up."""
    late = [t for t in manager_steps(assignment) if is_overdue(t, today)]
    return sorted(late, key=lambda t: (not t.definition.is_compliance, t.due_date))


def waits_on(assignment: OnboardingAssignment, party: TaskParty, today: date) -> list[TaskInstance]:
    """The late steps this person is holding up."""
    return [t for t in late_steps(assignment, today) if waiting_on(t) == party]


def waits_on_any(assignment: OnboardingAssignment, items: Sequence[Escalation]) -> bool:
    """True while a step behind one of these items still waits on the person it is for."""
    asked = {(x, i.send_to) for i in items for x in i.task_ids}
    return any((str(t.id), waiting_on(t)) in asked for t in assignment.tasks)


def recipients(assignment: OnboardingAssignment, today: date) -> list[RecipientOut]:
    """Who HR can write to: only people a late step waits on.

    The manager is also there when a buddy is missing, as they choose one, and when nothing is
    late, for a general update.
    """
    late = late_steps(assignment, today)
    found = {waiting_on(t) for t in late}
    if assignment.buddy_id is None or not late:
        found.add(TaskParty.MANAGER)
    return [
        RecipientOut.model_validate({"party": p, "name": owner_name(p, assignment)})
        for p in REACHABLE
        if p in found
    ]


def check_recipient(assignment: OnboardingAssignment, party: TaskParty, today: date) -> None:
    if party not in {r.party for r in recipients(assignment, today)}:
        raise InvalidRequestError(
            f"No late step is waiting on {owner_name(party, assignment)}, so there is nothing to "
            "write to them about."
        )


def _as_list(first: str, late: Sequence[TaskInstance], party: TaskParty) -> str:
    """Many steps are easier to read one below the other, and the reader must know every one."""
    steps = "\n".join(
        f"- {t.definition.title}{' (mandatory)' if t.definition.is_compliance else ''}"
        for t in late
    )
    if party == TaskParty.JOINER:
        return (
            f"Hello {first}, these {len(late)} steps are late:\n{steps}\n"
            "Please finish them this week, and tell us if something is in your way."
        )
    return (
        f"{first} is waiting on you for {len(late)} steps:\n{steps}\n"
        "Please look at them this week, and tell us if you need help."
    )


def words_for(
    assignment: OnboardingAssignment, late: Sequence[TaskInstance], party: TaskParty
) -> tuple[str, str]:
    """The reason and the message, written by rules. `late` is what waits on this person."""
    first = assignment.employee.full_name.split()[0]
    if not late:
        if assignment.buddy_id is None:
            return (
                "No buddy has been chosen",
                f"{first} does not have a buddy yet. Please choose one this week.",
            )
        return (
            "HR would like an update",
            f"Could you share a short update on how {first}'s onboarding is going?",
        )
    training = [t for t in late if t.definition.is_compliance]
    titles, one = _titles(late), len(late) == 1
    reason = (
        f"Mandatory training overdue: {_titles(training)}"
        if training
        else f"Steps overdue: {titles}"
    )
    if party == TaskParty.JOINER:
        message = (
            f"Hello {first}, {titles} {'is' if one else 'are'} late. Please finish "
            f"{'it' if one else 'them'} this week, and tell us if something is in your way."
        )
    else:
        message = (
            f"{first} is waiting on you for {titles}. Please look at {'it' if one else 'them'} "
            "this week, and tell us if you need help."
        )
    if training:
        mandatory = "This" if len(training) == len(late) else _titles(training)
        message += f" {mandatory} is mandatory."
    if len(late) > _SHOWN_STEPS:
        message = _as_list(first, late, party)
    return reason, message


# What to ask whoever holds up a step. Any other reason uses the words for late steps.
_ASK = {
    DelayCause.NO_TIME: "{title} for {first} has no time yet. Please set one this week.",
    DelayCause.NOT_CONFIRMED: (
        "The time for {title} with {first} has passed. Please mark it as done, or set a new time "
        "if it did not take place."
    ),
    DelayCause.NOT_CHECKED: "{first} has sent their work for {title}. Please check it this week.",
    DelayCause.NOT_GIVEN: (
        "{first} is waiting for a file or link from you for {title}. Please share it this week."
    ),
}
# HR solves these another way, or there is nothing to chase.
_NO_MESSAGE = {DelayCause.NO_BUDDY, DelayCause.CANNOT_SIGN_IN, DelayCause.SESSION_AHEAD}


def words_for_step(task: TaskInstance, party: TaskParty, cause: DelayCause) -> str | None:
    """A message about one late step that asks for exactly what is missing."""
    if party not in REACHABLE or cause in _NO_MESSAGE:
        return None
    first, title = task.assignment.employee.full_name.split()[0], task.definition.title
    mandatory = " This is mandatory." if task.definition.is_compliance else ""
    if party == TaskParty.JOINER and cause == DelayCause.SENT_BACK:
        return (
            f"Hello {first}, changes were asked for on {title}. Please make them and send it "
            f"again this week, and tell us if something is in your way.{mandatory}"
        )
    if party != TaskParty.JOINER and cause in _ASK:
        return _ASK[cause].format(first=first, title=title) + mandatory
    return words_for(task.assignment, [task], party)[1]


def late_table(
    session: Session, assignment: OnboardingAssignment, today: date
) -> list[LateStepOut]:
    """Every late step with its reason, who holds it up and what to send them."""
    told: dict[tuple[str, TaskParty], datetime] = {}
    for item in session.scalars(
        select(Escalation)
        .where(Escalation.assignment_id == assignment.id, Escalation.sent_at.is_not(None))
        .order_by(Escalation.sent_at)
    ):
        told |= {(x, item.send_to): item.sent_at for x in item.task_ids if item.sent_at}
    late = sorted(
        assignment.tasks,
        key=lambda t: (not t.definition.is_compliance, t.due_date, t.definition.position),
    )
    found = []
    for task in late:
        cause, owner = cause_of(task, today), waiting_on(task)
        if cause is None or owner is None:
            continue
        found.append(
            LateStepOut(
                task_id=task.id,
                cause=cause,
                owner=owner,
                owner_name=owner_name(owner, assignment),
                days_late=(today - task.due_date).days,
                message=words_for_step(task, owner, cause),
                messaged_at=told.get((str(task.id), owner)),
            )
        )
    return found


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


def _reminders(
    assignment: OnboardingAssignment, alert: RiskAlert | None
) -> list[tuple[EscalationKind, bool, str, str, str]]:
    """What only the manager can do, late steps aside: what it is, whether it is needed now, why,
    what to say, and how it ends."""
    first = assignment.employee.full_name.split()[0]
    since = f" since {alert.created_at.day} {alert.created_at:%b}" if alert else ""
    return [
        (
            EscalationKind.NO_BUDDY,
            assignment.buddy_id is None,
            "No buddy has been chosen",
            f"{first} does not have a buddy yet. Please choose one this week.",
            "A buddy has been chosen.",
        ),
        (
            EscalationKind.ALERT_UNANSWERED,
            alert is not None,
            f"An alert has had no response{since}",
            f"There is an open alert for {first}. A short talk this week may help.",
            "The alert has been answered.",
        ),
    ]


def _covers(item: Escalation, alert: RiskAlert | None) -> bool:
    """This reminder is open, or HR closed it. A newer alert is a new reason to write."""
    if item.status in OPEN:
        return True
    if alert is not None and item.created_at < alert.created_at:
        return False
    # Closing by itself comes after HR's own decision, so then the times differ.
    return item.decided_at is not None and item.decided_at == item.updated_at


# Keeping the queue up to date


@dataclass
class _Changes:
    overdue: list[TaskInstance] = field(default_factory=list)
    add: list[Escalation] = field(default_factory=list)
    # Finished, or no longer waiting on the person it was written to.
    settle: list[tuple[Escalation, str]] = field(default_factory=list)
    # Still right, but about other steps than before.
    rewrite: list[tuple[Escalation, list[TaskInstance]]] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.overdue or self.add or self.settle or self.rewrite)


def _find_changes(session: Session, joiners: Joiners, settings: Settings) -> _Changes:
    changes, now, today = _Changes(), datetime.now(UTC), settings.today()
    items: dict[uuid.UUID, list[Escalation]] = {}
    ids = [a.id for a in joiners]
    for item in session.scalars(select(Escalation).where(Escalation.assignment_id.in_(ids))):
        items.setdefault(item.assignment_id, []).append(item)
    alerts = unanswered_alerts(session, joiners)

    for a in joiners:
        known = items.get(a.id, [])
        late = late_steps(a, today)
        changes.overdue += [
            t for t in a.tasks if is_overdue(t, today) and t.overdue_logged_for != t.due_date
        ]

        calm = hr_readiness(a, settings).band == ReadinessBand.ON_TRACK
        groups = {
            EscalationKind.COMPLIANCE_OVERDUE: [t for t in late if t.definition.is_compliance],
            # Someone on track needs no reminder, but a manager who holds them up does.
            EscalationKind.WORK_OVERDUE: [
                t
                for t in late
                if not t.definition.is_compliance
                and (not calm or waiting_on(t) == TaskParty.MANAGER)
            ],
        }
        waiting = {str(t.id): waiting_on(t) for t in a.tasks}
        for (kind, tasks), party in product(groups.items(), REACHABLE):
            same = [i for i in known if i.kind == kind and i.send_to == party]
            # Something HR already decided on does not come back unless a new step is late.
            decided = {x for i in same if i.decided_by is not None for x in i.task_ids}
            # Nor does something HR has already written to them about in another message.
            told = {
                x
                for i in known
                if i.kind != kind and i.send_to == party and i.sent_at
                for x in i.task_ids
            }
            decided |= told
            theirs = [t for t in tasks if waiting_on(t) == party]
            new = [t for t in theirs if str(t.id) not in decided]
            still_open = False
            for item in (i for i in same if i.status in OPEN):
                if item.task_ids and not any(waiting.get(x) == party for x in item.task_ids):
                    finished = all(waiting.get(x) is None for x in item.task_ids)
                    who = owner_name(party, a)
                    text = (
                        "The late steps are finished."
                        if finished
                        else f"This is no longer waiting on {who}."
                    )
                    changes.settle.append((item, text))
                    continue
                # HR's own words stay as they are. A draft made by rules follows the facts.
                untouched = item.status == EscalationStatus.PENDING and item.source == "fallback"
                if untouched and item.task_ids and told.issuperset(item.task_ids):
                    who = owner_name(party, a)
                    changes.settle.append((item, f"HR has already written to {who} about this."))
                    continue
                still_open = True
                if untouched and new and {str(t.id) for t in new} != set(item.task_ids):
                    changes.rewrite.append((item, new))
            if new and not still_open:
                reason, message = words_for(a, new, party)
                changes.add.append(
                    Escalation(
                        assignment_id=a.id,
                        kind=kind,
                        send_to=party,
                        reason=reason,
                        message=message,
                        task_ids=[str(t.id) for t in new],
                        source="fallback",
                        updated_at=now,
                    )
                )

        # HR's own draft closes too once nothing in it waits on its reader, as it cannot be sent.
        for item in known:
            own = item.kind == EscalationKind.RAISED_BY_HR
            if not own or item.status != EscalationStatus.PENDING or not item.task_ids:
                continue
            if all(waiting.get(x) != item.send_to for x in item.task_ids):
                who = owner_name(item.send_to, a)
                changes.settle.append((item, f"This is no longer waiting on {who}."))

        alert = alerts.get(a.id)
        for kind, needed, reason, message, ending in _reminders(a, alert):
            same = [i for i in known if i.kind == kind]
            if not needed:
                changes.settle += [(i, ending) for i in same if i.status in OPEN]
            elif not any(
                _covers(i, alert if kind != EscalationKind.NO_BUDDY else None) for i in same
            ):
                changes.add.append(
                    Escalation(
                        assignment_id=a.id,
                        kind=kind,
                        send_to=TaskParty.MANAGER,
                        reason=reason,
                        message=message,
                        task_ids=[],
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
                        send_to=TaskParty.JOINER
                        if survey.visibility == SurveyVisibility.HR_CONFIDENTIAL
                        else TaskParty.MANAGER,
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
    ids = [a.id for a in joiners]  # Before they expire, or each would be loaded one by one.
    session.expire_all()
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
    for item, text in changes.settle:
        item.status, item.updated_at = EscalationStatus.RESOLVED, datetime.now(UTC)
        item.resolution = text
        audit.record(session, None, "escalation", item.id, "resolve")
    for item, tasks in changes.rewrite:
        item.reason, item.message = words_for(tasks[0].assignment, tasks, item.send_to)
        item.task_ids, item.updated_at = [str(t.id) for t in tasks], datetime.now(UTC)
        audit.record(session, None, "escalation", item.id, "edit")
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


_URGENT = {
    EscalationKind.COMPLIANCE_OVERDUE,
    EscalationKind.LOW_CHECK_IN,
    EscalationKind.JOINER_MESSAGE,
}


def is_urgent(item: Escalation, assignment: OnboardingAssignment) -> bool:
    """Late mandatory training is urgent, whoever noticed it."""
    training = {str(t.id) for t in assignment.tasks if t.definition.is_compliance}
    return item.kind in _URGENT or not training.isdisjoint(item.task_ids)


def person_for(assignment: OnboardingAssignment, party: TaskParty) -> uuid.UUID | None:
    return {
        TaskParty.JOINER: assignment.employee_id,
        TaskParty.MANAGER: assignment.manager_id,
        TaskParty.BUDDY: assignment.buddy_id,
    }.get(party)


def visible(actor: Actor) -> Select[Escalation]:
    """Nobody gets HR powers over their own onboarding."""
    return (
        select(Escalation)
        .join(OnboardingAssignment, OnboardingAssignment.id == Escalation.assignment_id)
        .where(
            OnboardingAssignment.employee_id != actor.id,
            OnboardingAssignment.status == AssignmentStatus.ACTIVE,
        )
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
                joinedload(OnboardingAssignment.buddy),
            )
        )
    }
    task_ids = {uuid.UUID(x) for i in items for x in i.task_ids}
    steps = {
        str(t.id): t.definition
        for t in session.scalars(
            select(TaskInstance)
            .where(TaskInstance.id.in_(task_ids))
            .options(joinedload(TaskInstance.definition))
        )
    }
    calls = planned_hr_calls(session, ids)
    staff = {x for i in items for x in (i.decided_by, i.sent_by, i.sent_to) if x}
    people = {u.id: u.full_name for u in session.scalars(select(User).where(User.id.in_(staff)))}
    return [
        EscalationOut(
            id=i.id,
            assignment_id=i.assignment_id,
            joiner_name=joiners[i.assignment_id].employee.full_name,
            department=joiners[i.assignment_id].employee.department.name,
            manager_name=joiners[i.assignment_id].manager.full_name,
            kind=i.kind,
            status=i.status,
            severity="high"
            if i.kind in _URGENT or any(steps[x].is_compliance for x in i.task_ids if x in steps)
            else "medium",
            confidential=i.confidential,
            send_to=i.send_to,
            send_to_name=people[i.sent_to]
            if i.sent_to
            else owner_name(i.send_to, joiners[i.assignment_id]),
            receiver_id=i.sent_to or person_for(joiners[i.assignment_id], i.send_to),
            reason=i.reason,
            message=i.message,
            tasks=[steps[x].title for x in i.task_ids if x in steps],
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
    confidential: bool | None,
    limit: int,
    offset: int,
) -> tuple[list[EscalationOut], Pagination]:
    """Confidential and mandatory items first, then the oldest."""
    query = visible(actor).where(Escalation.status == status)
    if kind is not None:
        query = query.where(Escalation.kind == kind)
    if confidential is not None:
        query = query.where(Escalation.confidential.is_(confidential))
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    order = _URGENT_FIRST
    if status != EscalationStatus.PENDING:
        order = (Escalation.updated_at.desc(), Escalation.id.asc())
    items = session.scalars(query.order_by(*order).limit(limit).offset(offset)).all()
    return _out(session, items), Pagination(limit=limit, offset=offset, total=total)


def everything(session: Session, actor: Actor) -> list[EscalationOut]:
    """All that is still open, however many there are, in the order of the queue."""
    query = visible(actor).where(Escalation.status.in_(OPEN)).order_by(*_URGENT_FIRST)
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
    query = visible(actor).where(Escalation.id == item_id)
    if lock:
        query = query.with_for_update(of=Escalation).execution_options(populate_existing=True)
    item = session.scalar(query)
    if item is None:
        raise NotFoundError("That item was not found.")
    return item


def decide(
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
    session: Session, actor: Actor, assignment_id: uuid.UUID, body: EscalationIn, today: date
) -> Saved:
    assignment = one_joiner(session, actor, assignment_id)
    if body.task_id is None:
        check_recipient(assignment, body.send_to, today)
        steps = waits_on(assignment, body.send_to, today)
    else:
        steps = [t for t in assignment.tasks if t.id == body.task_id]
        if not steps:
            raise NotFoundError("That step was not found.")
        if not is_overdue(steps[0], today) or waiting_on(steps[0]) != body.send_to:
            raise ConflictError(
                f"This step is no longer waiting on {owner_name(body.send_to, assignment)}. "
                "Please refresh."
            )
    item = Escalation(
        assignment_id=assignment.id,
        kind=EscalationKind.RAISED_BY_HR,
        send_to=body.send_to,
        reason=body.reason,
        message=body.message,
        task_ids=[str(t.id) for t in steps],
        source="hr",
        updated_at=datetime.now(UTC),
    )
    session.add(item)
    session.flush()
    audit.record(session, actor, "escalation", item.id, "open", after={"kind": item.kind.value})
    if body.send_now:
        return approve(session, actor, item.id, item.message)
    return Saved(id=item.id, status=item.status)


def still_pending(item: Escalation) -> None:
    if item.status != EscalationStatus.PENDING:
        raise ConflictError("Someone has already decided on this. Please refresh.")


def edit(session: Session, actor: Actor, item_id: uuid.UUID, message: str) -> Saved:
    item = one_item(session, actor, item_id, lock=True)
    still_pending(item)
    item.message, item.source, item.updated_at = message, "hr", datetime.now(UTC)
    audit.record(session, actor, "escalation", item.id, "edit")
    return Saved(id=item.id, status=item.status)


def receiver_of(assignment: OnboardingAssignment, item: Escalation) -> uuid.UUID:
    """The person it goes to now, checked again as steps move while a draft waits."""
    if item.kind == EscalationKind.NO_BUDDY and assignment.buddy_id is not None:
        raise ConflictError("A buddy has been chosen, so nothing was sent. Please refresh.")
    tasks = [t for t in assignment.tasks if str(t.id) in item.task_ids]
    person = person_for(assignment, item.send_to)
    if person is None or (tasks and all(waiting_on(t) != item.send_to for t in tasks)):
        raise ConflictError(
            f"This is no longer waiting on {owner_name(item.send_to, assignment)}, so it was not "
            "sent. You can dismiss it."
        )
    return person


def approve(session: Session, actor: Actor, item_id: uuid.UUID, message: str) -> Saved:
    """Send the message HR has just read, to the one person it is for."""
    item = one_item(session, actor, item_id, lock=True)
    still_pending(item)
    receiver = receiver_of(session.get_one(OnboardingAssignment, item.assignment_id), item)
    if message != item.message:
        item.message, item.source = message, "hr"
    return mark_sent(session, actor, [item], receiver, datetime.now(UTC))


def mark_sent(
    session: Session,
    actor: Actor,
    items: Sequence[Escalation],
    receiver: uuid.UUID,
    now: datetime,
) -> Saved:
    """One message about one joiner. The items share its words, and a manager gets it once."""
    first, note_id = items[0], None
    if first.send_to == TaskParty.MANAGER:
        note = HrManagerNote(
            author_id=actor.id,
            manager_id=receiver,
            assignment_id=first.assignment_id,
            body=first.message,
        )
        session.add(note)
        session.flush()
        note_id = note.id
    for item in items:
        item.sent_at, item.sent_by, item.sent_to, item.note_id = now, actor.id, receiver, note_id
        decide(session, actor, item, EscalationStatus.SENT, "approve")
    return Saved(id=first.id, status=EscalationStatus.SENT)


def resolve(session: Session, actor: Actor, item_id: uuid.UUID, note: str) -> Saved:
    item = one_item(session, actor, item_id, lock=True)
    if item.status not in OPEN:
        raise ConflictError("This is already closed. Please refresh.")
    action = "CONFIDENTIAL_RESOLVED" if item.confidential else "resolve"
    # A message about several things is closed as one.
    twins: Sequence[Escalation] = []
    if item.note_id is not None:
        same_message = select(Escalation).where(
            Escalation.note_id == item.note_id,
            Escalation.id != item.id,
            Escalation.status == EscalationStatus.SENT,
        )
        twins = session.scalars(same_message.with_for_update()).all()
    for one in [*twins, item]:
        one.resolution = note
        saved = decide(session, actor, one, EscalationStatus.RESOLVED, action)
    return saved


def dismiss(session: Session, actor: Actor, item_id: uuid.UUID, note: str) -> Saved:
    item = one_item(session, actor, item_id, lock=True)
    still_pending(item)
    item.resolution = note
    return decide(session, actor, item, EscalationStatus.DISMISSED, "dismiss")
