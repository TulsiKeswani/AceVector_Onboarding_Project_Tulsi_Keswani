"""What a busy HR person should know today, most important first.

The page and the AI summary are both built from this, so they can never disagree.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.settings import Settings
from app.models import OnboardingAssignment, TaskInstance
from app.models.enums import EscalationKind, InviteStatus, ReadinessBand, TaskParty, TaskStatus
from app.schemas.hr import (
    ComingUpOut,
    EscalationOut,
    HrJoinerOut,
    NeedOut,
    StuckOut,
    TodayFiguresOut,
    TodayOut,
)
from app.services.organisation import Joiners, owner_name
from app.services.progress import is_overdue, waiting_on

WEEK = timedelta(days=6)
REVIEW_FROM_DAY = 30
_WITH_PEOPLE = {TaskParty.MANAGER, TaskParty.BUDDY}


def days(number: int) -> str:
    return f"{number} day" if number == 1 else f"{number} days"


def _when_due(task: TaskInstance, today: date) -> str:
    late = (today - task.due_date).days
    return "due today" if late == 0 else f"{days(late)} late"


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


def _decisions(items: Sequence[EscalationOut]) -> list[tuple[int, NeedOut]]:
    """One row for each low check-in, and one for all of a joiner's other messages."""
    found = []
    messages: dict[uuid.UUID, list[EscalationOut]] = {}
    for item in items:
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
        found.append((0 if item.confidential else 1, need))
    for assignment_id, group in messages.items():
        first = min(group, key=lambda i: i.severity != "high")
        many = f"{len(group)} messages" if len(group) > 1 else "a message"
        urgent = first.severity == "high"
        need = NeedOut(
            kind="approval",
            assignment_id=assignment_id,
            joiner_name=first.joiner_name,
            title=f"Approve {many} to {first.manager_name}",
            detail=first.reason,
            urgent=urgent,
        )
        found.append((3 if urgent else 6, need))
    return found


def _own_work(
    assignment: OnboardingAssignment, today: date, now: datetime
) -> list[tuple[int, NeedOut]]:
    """What only HR can move for one joiner. HR also marks IT's steps, as IT does not sign in."""
    name, found = assignment.employee.full_name, []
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
        found.append((2, need))
    for task in sorted(assignment.tasks, key=lambda t: t.definition.position):
        owner = waiting_on(task)
        if owner not in {TaskParty.HR, TaskParty.IT} or task.due_date > today:
            continue
        when = _when_due(task, today)
        need = NeedOut(
            kind="step",
            assignment_id=assignment.id,
            task_id=task.id,
            joiner_name=name,
            title=task.definition.title,
            detail=f"Waiting on IT support, {when}."
            if owner == TaskParty.IT
            else f"Your step, {when}.",
            urgent=is_overdue(task, today),
        )
        found.append((4 if owner == TaskParty.HR else 5, need))
    if assignment.buddy_id is None and assignment.joining_date <= today + WEEK:
        need = NeedOut(
            kind="buddy",
            assignment_id=assignment.id,
            joiner_name=name,
            title="No buddy chosen",
            detail=f"{joining}. Ask {assignment.manager.full_name} to choose one.",
            urgent=assignment.joining_date <= today,
        )
        found.append((7, need))
    return found


def _stuck(assignment: OnboardingAssignment, band: ReadinessBand, today: date) -> StuckOut | None:
    late = _late(assignment, today)
    if not late:
        return None
    training = [t for t in late if t.definition.is_compliance]
    owners = [owner_name(owner, assignment) for t in late if (owner := waiting_on(t))]
    return StuckOut(
        assignment_id=assignment.id,
        joiner_name=assignment.employee.full_name,
        band=band,
        late_steps=len(late),
        days_late=max((today - t.due_date).days for t in late),
        missing=[t.definition.title for t in late],
        training=[t.definition.title for t in training],
        training_days_late=max(((today - t.due_date).days for t in training), default=0),
        sessions=[t.definition.title for t in late if _is_session(t)],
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
    pending: Sequence[EscalationOut],
    settings: Settings,
) -> TodayOut:
    """`rows` come ordered by who most needs attention."""
    today, now = settings.today(), datetime.now(UTC)
    zone = ZoneInfo(settings.app_timezone)
    by_id = {a.id: a for a in joiners}
    needs = _decisions(pending)
    for assignment in joiners:
        needs += _own_work(assignment, today, now)
    found = (_stuck(by_id[row.assignment_id], row.band, today) for row in rows)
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
        needs=[need for _, need in sorted(needs, key=lambda n: (n[0], n[1].joiner_name))],
        stuck=stuck,
        coming_up=sorted(coming, key=lambda c: (c.day, c.kind != "joins", c.joiner_name)),
    )
