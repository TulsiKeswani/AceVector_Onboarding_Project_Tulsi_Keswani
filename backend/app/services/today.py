"""What a busy HR person should know today, most important first.

The page and the AI summary are both built from this, so they can never disagree.
"""

import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.settings import Settings
from app.models import OnboardingAssignment, SupportIntervention, TaskInstance
from app.models.enums import (
    EscalationKind,
    EscalationStatus,
    InviteStatus,
    ReadinessBand,
    TaskParty,
    TaskStatus,
)
from app.schemas.hr import (
    ComingUpOut,
    EscalationOut,
    HrCallOut,
    HrJoinerOut,
    NeedOut,
    StuckOut,
    TodayFiguresOut,
    TodayOut,
)
from app.services.organisation import UNATTENDED_AFTER, Joiners, owner_name
from app.services.performance import compare
from app.services.progress import (
    asked_givers,
    is_overdue,
    needs_time,
    reminder_sent,
    session_is_ahead,
    to_confirm,
    to_give,
    waiting_on,
)
from app.services.risk import SignalCode

WEEK = timedelta(days=6)
REVIEW_FROM_DAY = 30
# How urgent, then how long it has waited: lower comes first.
Ranked = tuple[int, int, NeedOut]
_BESIDE_LATE_STEPS = {SignalCode.LINK_WAITING, SignalCode.SUPPORT_SUGGESTED}
_WITH_PEOPLE = {TaskParty.MANAGER, TaskParty.BUDDY}


def days(number: int) -> str:
    return f"{number} day" if number == 1 else f"{number} days"


def _when_due(task: TaskInstance, today: date) -> str:
    late = (today - task.due_date).days
    if late < 0:
        return f"due in {days(-late)}"
    return "due today" if late == 0 else f"{days(late)} late"


def _more(tasks: Sequence[TaskInstance]) -> str:
    return f" and {len(tasks) - 1} more" if len(tasks) > 1 else ""


def _reminder(task: TaskInstance, assignment: OnboardingAssignment) -> str:
    return f" {assignment.manager.full_name} sent a reminder." if reminder_sent(task) else ""


def _times_to_set(assignment: OnboardingAssignment, today: date) -> list[TaskInstance]:
    """Sessions that HR has to give a time."""
    found = [
        t
        for t in assignment.tasks
        if t.definition.accountable == TaskParty.HR and needs_time(t, today)
    ]
    return sorted(found, key=lambda t: (t.due_date, t.definition.position))


def _late(assignment: OnboardingAssignment, today: date) -> list[TaskInstance]:
    """Mandatory training first, then the oldest."""
    found = [t for t in assignment.tasks if is_overdue(t, today)]
    return sorted(
        found,
        key=lambda t: (not t.definition.is_compliance, t.due_date, t.definition.position),
    )


def _is_session(task: TaskInstance) -> bool:
    """Time a manager or buddy should have spent with someone who has already joined."""
    return task.definition.responsible in _WITH_PEOPLE and task.definition.due_day > 0


def _cannot_sign_in(assignment: OnboardingAssignment, today: date, now: datetime) -> str | None:
    """Why someone who has joined, or soon will, has no way in. None when nothing is wrong."""
    person = assignment.employee
    if person.password_hash is not None or assignment.joining_date > today + WEEK:
        return None
    if person.invite_status == InviteStatus.FAILED:
        return "Sign-up email failed"
    if person.invite_expires_at is not None:
        return "Sign-up link has expired" if person.invite_expires_at < now else None
    return "Not invited yet" if assignment.joining_date >= today else None


def _joining(assignment: OnboardingAssignment, today: date) -> str:
    away = (assignment.joining_date - today).days
    if away == 0:
        return "Joins today"
    return f"Joins in {days(away)}" if away > 0 else f"Joined {days(-away)} ago"


def _follow_up(item: EscalationOut, now: datetime) -> NeedOut | None:
    """A message that went out, but whose result nobody has written down."""
    if item.sent_at is None or now - item.sent_at <= UNATTENDED_AFTER:
        return None
    who = "" if item.confidential else f" to {item.send_to_name}"
    return NeedOut(
        kind="follow_up",
        assignment_id=item.assignment_id,
        joiner_name=item.joiner_name,
        title=f"Message{who} has no result yet",
        detail="In confidence. Do not tell the manager."
        if item.confidential
        else f"Sent {days((now - item.sent_at).days)} ago. {item.reason}.",
        confidential=item.confidential,
        urgent=False,
    )


def _decisions(items: Sequence[EscalationOut], now: datetime) -> list[Ranked]:
    """One row for each low check-in, and one for all of the drafts about a joiner."""
    found: list[Ranked] = []
    messages: dict[uuid.UUID, list[EscalationOut]] = {}
    for item in items:
        if item.status == EscalationStatus.SENT:
            if follow_up := _follow_up(item, now):
                found.append((0 if item.confidential else 7, 0, follow_up))
            continue
        if item.kind == EscalationKind.JOINER_MESSAGE:
            need = NeedOut(
                kind="message",
                assignment_id=item.assignment_id,
                joiner_name=item.joiner_name,
                title="Answer a private message",
                detail="In confidence. Do not tell the manager.",
                confidential=True,
                urgent=True,
            )
            found.append((0, 0, need))
            continue
        if item.kind != EscalationKind.LOW_CHECK_IN:
            messages.setdefault(item.assignment_id, []).append(item)
            continue
        need = NeedOut(
            kind="check_in",
            assignment_id=item.assignment_id,
            joiner_name=item.joiner_name,
            title="Follow up on a low check-in",
            detail="In confidence. Do not tell the manager."
            if item.confidential
            else "Shared with HR.",
            confidential=item.confidential,
            urgent=True,
        )
        found.append((0 if item.confidential else 1, 0, need))
    for assignment_id, group in messages.items():
        first = min(group, key=lambda i: i.severity != "high")
        people = " and ".join(dict.fromkeys(i.send_to_name for i in group))
        many = f"{len(group)} messages" if len(group) > 1 else "a message"
        urgent = first.severity == "high"
        need = NeedOut(
            kind="approval",
            assignment_id=assignment_id,
            joiner_name=first.joiner_name,
            title=f"Approve {many} to {people}",
            detail=first.reason,
            urgent=urgent,
        )
        found.append((3 if urgent else 6, 0, need))
    return found


def _own_work(
    assignment: OnboardingAssignment, unanswered: int | None, today: date, now: datetime
) -> list[Ranked]:
    """What only HR can move for one joiner. HR also marks IT's steps, as IT does not sign in."""
    name = assignment.employee.full_name
    found: list[Ranked] = []
    joining = _joining(assignment, today)
    if problem := _cannot_sign_in(assignment, today, now):
        need = NeedOut(
            kind="sign_up",
            assignment_id=assignment.id,
            joiner_name=name,
            title=problem,
            detail=f"{joining}. They cannot sign in yet.",
            urgent=assignment.joining_date <= today + timedelta(days=1),
        )
        found.append((2, (assignment.joining_date - today).days, need))
    unset = _times_to_set(assignment, today)
    if unset:
        first = unset[0]
        need = NeedOut(
            kind="session",
            assignment_id=assignment.id,
            task_id=first.id,
            joiner_name=name,
            title=f"Set a time: {first.definition.title}{_more(unset)}",
            detail=f"{_when_due(first, today).capitalize()}.{_reminder(first, assignment)}",
            urgent=is_overdue(first, today),
        )
        found.append((4, (first.due_date - today).days, need))
    to_attach = sorted(
        (t for t in assignment.tasks if TaskParty.HR in asked_givers(t)),
        key=lambda t: (t.due_date, t.definition.position),
    )
    if to_attach:
        first = to_attach[0]
        things = [m["title"] for m in to_give(first) if m["given_by"] == TaskParty.HR.value]
        need = NeedOut(
            kind="attach",
            assignment_id=assignment.id,
            task_id=first.id,
            joiner_name=name,
            title=f"Attach for them: {', '.join(things)}{_more(to_attach)}",
            detail=f"For “{first.definition.title}”, {_when_due(first, today)}",
            urgent=is_overdue(first, today),
        )
        found.append((4, (first.due_date - today).days, need))
    for rank, owner in ((4, TaskParty.HR), (5, TaskParty.IT)):
        due = [
            t
            for t in assignment.tasks
            if waiting_on(t) == owner
            and (t.due_date <= today or to_confirm(t) or t.status == TaskStatus.SUBMITTED)
            and t not in unset
            and t not in to_attach
            and not session_is_ahead(t)
        ]
        if not due:
            continue
        first = min(due, key=lambda t: (t.due_date, t.definition.position))
        detail = "Waiting on IT support" if owner == TaskParty.IT else "Waiting on HR"
        if first.status == TaskStatus.SUBMITTED:
            detail = "Sent for you to check"
        elif to_confirm(first):
            detail = "The session time has passed. Mark it as done if it took place"
        else:
            detail += f", {_when_due(first, today)}"
        need = NeedOut(
            kind="step",
            assignment_id=assignment.id,
            task_id=first.id,
            joiner_name=name,
            title=f"{first.definition.title}{_more(due)}",
            detail=f"{detail}.{_reminder(first, assignment)}",
            urgent=is_overdue(first, today),
        )
        found.append((rank, (first.due_date - today).days, need))
    if unanswered:
        manager = assignment.manager.full_name
        need = NeedOut(
            kind="reminder",
            assignment_id=assignment.id,
            joiner_name=name,
            title=f"Remind {manager} about an alert",
            detail=f"No response for {days(unanswered)}.",
            urgent=False,
        )
        found.append((8, -unanswered, need))
    if assignment.buddy_id is None and assignment.joining_date <= today + WEEK:
        need = NeedOut(
            kind="buddy",
            assignment_id=assignment.id,
            joiner_name=name,
            title="No buddy chosen",
            detail=f"{joining}. Ask {assignment.manager.full_name} to choose one.",
            urgent=assignment.joining_date <= today,
        )
        found.append((9, (assignment.joining_date - today).days, need))
    return found


def _help_asked(item: SupportIntervention, assignment: OnboardingAssignment) -> Ranked:
    """A manager raised something with IT or HR. IT does not sign in, so HR gets both."""
    need = NeedOut(
        kind="help",
        assignment_id=assignment.id,
        joiner_name=assignment.employee.full_name,
        title=f"{assignment.manager.full_name} asked for help",
        detail=item.message,
        urgent=True,
    )
    return 3, 0, need


def _call(
    call: HrCallOut, assignment: OnboardingAssignment, now: datetime, zone: ZoneInfo
) -> Ranked:
    """On the day, and afterwards until HR says that it took place. The topic stays out."""
    local = call.starts_at.astimezone(zone)
    clock = f"{local:%I:%M %p}".lstrip("0").lower()
    over = call.starts_at <= now
    need = NeedOut(
        kind="call",
        assignment_id=assignment.id,
        joiner_name=assignment.employee.full_name,
        title="Did your call take place?" if over else f"Call today at {clock}",
        detail=f"It was planned for {local.day} {local:%b}, {clock}."
        if over
        else f"Planned by {call.planned_by}.",
        urgent=not over,
    )
    return 4 if over else 1, 0, need


def _stuck(assignment: OnboardingAssignment, row: HrJoinerOut, today: date) -> StuckOut | None:
    late = _late(assignment, today)
    notes = [s.detail for s in row.signals if s.code in _BESIDE_LATE_STEPS]
    if not late and not notes and row.band == ReadinessBand.ON_TRACK:
        return None
    training = [t for t in late if t.definition.is_compliance]
    # Without a late step, the manager is the one who can help.
    owners = [owner_name(owner, assignment) for t in late if (owner := waiting_on(t))]
    owners = owners or [assignment.manager.full_name]
    return StuckOut(
        assignment_id=assignment.id,
        joiner_name=assignment.employee.full_name,
        band=row.band,
        late_steps=len(late),
        days_late=max(((today - t.due_date).days for t in late), default=0),
        missing=[t.definition.title for t in late],
        training=[t.definition.title for t in training],
        training_days_late=max(((today - t.due_date).days for t in training), default=0),
        sessions=[t.definition.title for t in late if _is_session(t)],
        notes=notes,
        waiting_on=list(dict.fromkeys(owners)),
    )


def _coming_up(assignment: OnboardingAssignment, today: date, now: datetime) -> list[ComingUpOut]:
    """Joining days, reviews, check-ins and mandatory training. Routine steps are left out."""
    name, found = assignment.employee.full_name, []

    def add(kind: str, day: date, title: str, detail: str, ready: bool = True) -> None:
        found.append(
            ComingUpOut.model_validate(
                {
                    "kind": kind,
                    "day": day,
                    "assignment_id": assignment.id,
                    "joiner_name": name,
                    "title": title,
                    "detail": detail,
                    "ready": ready,
                }
            )
        )

    if today <= assignment.joining_date <= today + WEEK:
        before = [t for t in assignment.tasks if t.definition.due_day < 0]
        left = sum(t.status != TaskStatus.COMPLETED for t in before)
        gaps = [f"{left} of {len(before)} steps before joining not done"] if left else []
        if assignment.buddy_id is None:
            gaps.append("no buddy")
        if _cannot_sign_in(assignment, today, now):
            gaps.append("cannot sign in")
        add("joins", assignment.joining_date, "First day", ", ".join(gaps) or "Ready", not gaps)
    for task in sorted(assignment.tasks, key=lambda t: t.definition.position):
        owner, definition = waiting_on(task), task.definition
        if owner is None or not today <= task.due_date <= today + WEEK:
            continue
        if definition.survey_checkpoint is not None:
            kind = "check_in"
        elif definition.is_compliance:
            kind = "training"
        elif definition.due_day >= REVIEW_FROM_DAY and definition.responsible != TaskParty.JOINER:
            kind = "review"
        else:
            continue
        who = owner_name(owner, assignment)
        add(kind, task.due_date, definition.title, "Mandatory" if kind == "training" else who)
    return found


def build(
    joiners: Joiners,
    rows: Sequence[HrJoinerOut],
    queue: Sequence[EscalationOut],
    unanswered: Mapping[uuid.UUID, int],
    asked: Sequence[SupportIntervention],
    calls: Mapping[uuid.UUID, HrCallOut],
    settings: Settings,
) -> TodayOut:
    """`rows` come ordered by who most needs attention."""
    today, now = settings.today(), datetime.now(UTC)
    zone = ZoneInfo(settings.app_timezone)
    by_id = {a.id: a for a in joiners}
    needs = _decisions(queue, now)
    for assignment in joiners:
        needs += _own_work(assignment, unanswered.get(assignment.id), today, now)
    needs += [_help_asked(item, by_id[item.assignment_id]) for item in asked]
    needs += [
        _call(call, by_id[assignment_id], now, zone)
        for assignment_id, call in calls.items()
        if call.starts_at.astimezone(zone).date() <= today
    ]
    found = (_stuck(by_id[row.assignment_id], row, today) for row in rows)
    stuck = [s for s in found if s is not None]
    coming = [item for a in joiners for item in _coming_up(a, today, now)]
    tasks = [t for a in joiners for t in a.tasks]
    bands = [row.band for row in rows]
    return TodayOut(
        day=today,
        figures=TodayFiguresOut(
            joiners=len(joiners),
            on_track=bands.count(ReadinessBand.ON_TRACK),
            at_risk=bands.count(ReadinessBand.AT_RISK),
            delayed=bands.count(ReadinessBand.DELAYED),
            late_steps=sum(s.late_steps for s in stuck),
            training_late=sum(bool(s.training) for s in stuck),
            sessions_missed=sum(len(s.sessions) for s in stuck),
            finished_today=sum(
                t.completed_at is not None and t.completed_at.astimezone(zone).date() == today
                for t in tasks
            ),
        ),
        needs=[need for _, _, need in sorted(needs, key=lambda n: (*n[:2], n[2].joiner_name))],
        stuck=stuck,
        coming_up=sorted(coming, key=lambda c: (c.day, c.kind != "joins", c.joiner_name)),
        progress=compare(joiners, today, zone),
    )
