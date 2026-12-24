"""What HR sees across every joiner, limited by the privacy rules in architecture.md 9.3."""

import uuid
from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, aliased

from app.core.access import Actor
from app.core.errors import NotFoundError
from app.core.settings import Settings
from app.models import (
    Department,
    Feedback,
    HrManagerNote,
    OnboardingAssignment,
    RaciTemplate,
    RiskAlert,
    SupportIntervention,
    TaskInstance,
    User,
)
from app.models.enums import (
    AlertStatus,
    AssignmentStatus,
    BlockerTag,
    Phase,
    ReadinessBand,
    TaskParty,
    TaskStatus,
    UserRole,
)
from app.schemas.common import Pagination
from app.schemas.hr import (
    ChoiceOut,
    DepartmentOut,
    FeedbackInsightOut,
    HrJoinerDetailOut,
    HrJoinerOut,
    HrNoteSentOut,
    ManagerChoiceOut,
    OptionsOut,
    OverviewOut,
    OwnerCountOut,
    SuggestedNoteOut,
    SupportStatusOut,
    SurveyInsightOut,
    TemplateChoiceOut,
    WorkItemOut,
)
from app.schemas.joiner import PhaseProgressOut
from app.schemas.manager import SignalOut
from app.services.journey import assignment_details, phase_for, task_out
from app.services.progress import (
    completion_percent,
    current_day,
    expected_percent,
    is_overdue,
    waiting_on,
)
from app.services.risk import HrReadiness, for_hr
from app.services.survey_insights import summarise
from app.services.team import COMING_UP, active_alerts, history, readiness_of

UNATTENDED_AFTER = timedelta(days=2)
HR_PARTIES = {TaskParty.HR, TaskParty.IT}
_BAND_ORDER = {ReadinessBand.DELAYED: 0, ReadinessBand.AT_RISK: 1, ReadinessBand.ON_TRACK: 2}

Joiners = Sequence[OnboardingAssignment]


def _active(actor: Actor) -> Select[OnboardingAssignment]:
    """Nobody gets HR powers over their own onboarding."""
    return select(OnboardingAssignment).where(
        OnboardingAssignment.status == AssignmentStatus.ACTIVE,
        OnboardingAssignment.employee_id != actor.id,
    )


def everyone(session: Session, actor: Actor) -> Joiners:
    order = (OnboardingAssignment.joining_date.desc(), OnboardingAssignment.id)
    return session.scalars(_active(actor).options(*assignment_details()).order_by(*order)).all()


def one_joiner(session: Session, actor: Actor, assignment_id: uuid.UUID) -> OnboardingAssignment:
    found = session.scalar(
        _active(actor)
        .where(OnboardingAssignment.id == assignment_id)
        .options(*assignment_details())
    )
    if found is None:
        raise NotFoundError("That joiner was not found.")
    return found


def hr_readiness(assignment: OnboardingAssignment, settings: Settings) -> HrReadiness:
    return for_hr(readiness_of(assignment, settings))


def _all_tasks(joiners: Joiners) -> list[TaskInstance]:
    return [t for a in joiners for t in a.tasks]


def _bands(joiners: Joiners, settings: Settings) -> dict[ReadinessBand, int]:
    counts = Counter(hr_readiness(a, settings).band for a in joiners)
    return {band: counts[band] for band in ReadinessBand}


def _phases(tasks: Sequence[TaskInstance]) -> list[PhaseProgressOut]:
    return [
        PhaseProgressOut(
            phase=phase,
            completed=sum(t.status == TaskStatus.COMPLETED for t in group),
            total=len(group),
        )
        for phase in Phase
        for group in [[t for t in tasks if t.definition.phase == phase]]
    ]


def overdue_by_owner(joiners: Joiners, today: date) -> list[OwnerCountOut]:
    """Most overdue work first."""
    tasks: Counter[TaskParty] = Counter()
    people: dict[TaskParty, set[uuid.UUID]] = {}
    for task in _all_tasks(joiners):
        owner = waiting_on(task)
        if owner is not None and is_overdue(task, today):
            tasks[owner] += 1
            people.setdefault(owner, set()).add(task.assignment_id)
    return [
        OwnerCountOut(owner=owner, tasks=count, joiners=len(people[owner]))
        for owner, count in tasks.most_common()
    ]


def _by_department(joiners: Joiners) -> dict[str, list[OnboardingAssignment]]:
    groups: dict[str, list[OnboardingAssignment]] = {}
    for assignment in sorted(joiners, key=lambda a: a.employee.department.name):
        groups.setdefault(assignment.employee.department.name, []).append(assignment)
    return groups


def _completed_between(tasks: Iterable[TaskInstance], start: datetime, end: datetime) -> int:
    return sum(t.completed_at is not None and start <= t.completed_at < end for t in tasks)


def _department(group: Joiners, survey_average: float | None, settings: Settings) -> DepartmentOut:
    today, tasks = settings.today(), _all_tasks(group)
    late = Counter(t.definition.phase for t in tasks if is_overdue(t, today))
    department = group[0].employee.department
    # Whole days, ending tonight, so the figures do not shift during the day.
    end = datetime.combine(today + timedelta(days=1), time(), ZoneInfo(settings.app_timezone))
    week = timedelta(days=7)
    return DepartmentOut(
        id=department.id,
        name=department.name,
        joiners=len(group),
        completion_percent=completion_percent(tasks),
        expected_percent=expected_percent(tasks, today),
        overdue=late.total(),
        bands=_bands(group, settings),
        slowest_phase=late.most_common(1)[0][0] if late else None,
        completed_last_7_days=_completed_between(tasks, end - week, end),
        completed_previous_7_days=_completed_between(tasks, end - 2 * week, end - week),
        survey_average=survey_average,
    )


def _surveys(
    groups: dict[str, list[OnboardingAssignment]], minimum: int
) -> tuple[SurveyInsightOut, dict[str, float | None]]:
    latest = {name: [a.surveys[-1] for a in group if a.surveys] for name, group in groups.items()}
    result = summarise({name: [s.rating for s in found] for name, found in latest.items()}, minimum)
    answers = [s for found in latest.values() for s in found]
    named = Counter(s.blocker_tag for s in answers if s.blocker_tag != BlockerTag.NONE)
    insight = SurveyInsightOut(
        responses=len(answers),
        min_responses=minimum,
        average=result.overall,
        blockers=[tag for tag, count in named.most_common() if count >= minimum],
    )
    return insight, result.by_department


def overview(session: Session, joiners: Joiners, settings: Settings) -> OverviewOut:
    today, tasks, groups = settings.today(), _all_tasks(joiners), _by_department(joiners)
    surveys, averages = _surveys(groups, settings.survey_min_cohort)
    given = [
        count
        for (count,) in session.execute(
            select(func.count())
            .where(Feedback.assignment_id.in_([a.id for a in joiners]))
            .group_by(Feedback.assignment_id)
        )
    ]
    owners = overdue_by_owner(joiners, today)
    return OverviewOut(
        active_joiners=len(joiners),
        completion_percent=completion_percent(tasks),
        expected_percent=expected_percent(tasks, today),
        bands=_bands(joiners, settings),
        overdue=sum(o.tasks for o in owners),
        overdue_by_owner=owners,
        without_buddy=sum(a.buddy_id is None for a in joiners),
        phases=_phases(tasks),
        departments=[
            _department(group, averages[name], settings) for name, group in groups.items()
        ],
        surveys=surveys,
        feedback=FeedbackInsightOut(
            given=sum(given), joiners=len(given), joiners_without=len(joiners) - len(given)
        ),
    )


def _signals(assignment: OnboardingAssignment, readiness: HrReadiness) -> list[SignalOut]:
    titles = {str(t.id): t.definition.title for t in assignment.tasks}
    return [
        SignalOut(
            code=s.code, detail=s.detail, tasks=[titles[x] for x in s.evidence_ids if x in titles]
        )
        for s in readiness.signals
    ]


def joiner_row(
    assignment: OnboardingAssignment, alert: RiskAlert | None, settings: Settings
) -> HrJoinerOut:
    today, tasks = settings.today(), assignment.tasks
    readiness = hr_readiness(assignment, settings)
    day = current_day(assignment.joining_date, today)
    return HrJoinerOut(
        assignment_id=assignment.id,
        full_name=assignment.employee.full_name,
        designation=assignment.employee.designation,
        department=assignment.employee.department.name,
        manager_id=assignment.manager_id,
        manager_name=assignment.manager.full_name,
        buddy_name=assignment.buddy.full_name if assignment.buddy else None,
        joining_date=assignment.joining_date,
        current_day=day,
        phase=phase_for(day),
        completion_percent=completion_percent(tasks),
        expected_percent=expected_percent(tasks, today),
        band=readiness.band,
        phases=_phases(tasks),
        signals=_signals(assignment, readiness),
        overdue=sum(is_overdue(t, today) for t in tasks),
        alert_status=alert.status if alert else None,
    )


def joiner_rows(session: Session, joiners: Joiners, settings: Settings) -> list[HrJoinerOut]:
    """Those who most need attention come first."""
    alerts = active_alerts(session, [a.id for a in joiners])
    rows = [joiner_row(a, alerts.get(a.id), settings) for a in joiners]
    return sorted(rows, key=lambda r: (_BAND_ORDER[r.band], -r.overdue, r.full_name))


def filter_rows(
    rows: Sequence[HrJoinerOut],
    search: str | None,
    department: str | None,
    phase: Phase | None,
    band: ReadinessBand | None,
) -> list[HrJoinerOut]:
    words = (search or "").casefold().split()
    return [
        r
        for r in rows
        if all(w in f"{r.full_name} {r.designation} {r.manager_name}".casefold() for w in words)
        and department in (None, r.department)
        and phase in (None, r.phase)
        and band in (None, r.band)
    ]


def page[T](items: Sequence[T], limit: int, offset: int) -> tuple[list[T], Pagination]:
    return list(items[offset : offset + limit]), Pagination(
        limit=limit, offset=offset, total=len(items)
    )


def notes_query() -> Select[HrManagerNote, str, str, str]:
    author, manager, joiner = aliased(User), aliased(User), aliased(User)
    return (
        select(HrManagerNote, author.full_name, manager.full_name, joiner.full_name)
        .join(author, author.id == HrManagerNote.author_id)
        .join(manager, manager.id == HrManagerNote.manager_id)
        .outerjoin(OnboardingAssignment, OnboardingAssignment.id == HrManagerNote.assignment_id)
        .outerjoin(joiner, joiner.id == OnboardingAssignment.employee_id)
        .order_by(HrManagerNote.created_at.desc(), HrManagerNote.id)
    )


def _notes(session: Session, query: Select[HrManagerNote, str, str, str]) -> list[HrNoteSentOut]:
    return [
        HrNoteSentOut(
            id=note.id,
            author_name=author,
            manager_name=manager,
            joiner_name=joiner,
            body=note.body,
            shared_with_joiner=note.shared_with_joiner,
            created_at=note.created_at,
            read=note.manager_read_at is not None,
        )
        for note, author, manager, joiner in session.execute(query)
    ]


def list_notes(session: Session, limit: int, offset: int) -> tuple[list[HrNoteSentOut], Pagination]:
    total = session.scalar(select(func.count()).select_from(HrManagerNote)) or 0
    notes = _notes(session, notes_query().limit(limit).offset(offset))
    return notes, Pagination(limit=limit, offset=offset, total=total)


def joiner_detail(
    session: Session, actor: Actor, assignment: OnboardingAssignment, settings: Settings
) -> HrJoinerDetailOut:
    alert = active_alerts(session, [assignment.id]).get(assignment.id)
    support = session.scalars(
        select(SupportIntervention)
        .where(SupportIntervention.assignment_id == assignment.id)
        .order_by(SupportIntervention.created_at.desc())
    ).all()
    notes = _notes(session, notes_query().where(HrManagerNote.assignment_id == assignment.id))
    alert_ids = session.scalars(
        select(RiskAlert.id).where(RiskAlert.assignment_id == assignment.id)
    )
    titles = (
        {t.id: t.definition.title for t in assignment.tasks}
        | {assignment.id: "Onboarding plan"}
        | dict.fromkeys(alert_ids, "Alert")
        | {s.id: "Support" for s in support}
        | {n.id: "Note to manager" for n in notes}
    )
    tasks = sorted(assignment.tasks, key=lambda t: t.definition.position)
    return HrJoinerDetailOut(
        **joiner_row(assignment, alert, settings).model_dump(),
        email=assignment.employee.email,
        can_sign_in=assignment.employee.password_hash is not None,
        tasks=[task_out(t, actor, settings.today(), exceptions=True) for t in tasks],
        feedback_count=session.scalar(
            select(func.count()).where(Feedback.assignment_id == assignment.id)
        )
        or 0,
        support=[
            SupportStatusOut(id=s.id, type=s.type, status=s.status, created_at=s.created_at)
            for s in support
        ],
        notes=notes,
        history=history(session, titles),
    )


def _owner_name(owner: TaskParty, assignment: OnboardingAssignment) -> str:
    if owner == TaskParty.JOINER:
        return assignment.employee.full_name
    if owner == TaskParty.MANAGER:
        return assignment.manager.full_name
    if owner == TaskParty.BUDDY and assignment.buddy is not None:
        return assignment.buddy.full_name
    return "IT support" if owner == TaskParty.IT else "HR team"


def work_items(joiners: Joiners, today: date) -> list[WorkItemOut]:
    """Open work that is overdue, waiting for a check, or due within a week. Oldest first."""
    items = []
    for assignment in joiners:
        for task in assignment.tasks:
            owner = waiting_on(task)
            if owner is None:
                continue
            if task.status != TaskStatus.SUBMITTED and task.due_date > today + COMING_UP:
                continue
            items.append(
                WorkItemOut(
                    task_id=task.id,
                    assignment_id=assignment.id,
                    joiner_name=assignment.employee.full_name,
                    department=assignment.employee.department.name,
                    title=task.definition.title,
                    owner=owner,
                    owner_name=_owner_name(owner, assignment),
                    is_compliance=task.definition.is_compliance,
                    due_date=task.due_date,
                    is_overdue=is_overdue(task, today),
                    for_hr=owner in HR_PARTIES,
                )
            )
    return sorted(items, key=lambda i: (i.due_date, i.joiner_name, i.title))


def _join(titles: Sequence[str]) -> str:
    return " and ".join(filter(None, [", ".join(titles[:-1]), titles[-1]]))


def suggested_notes(session: Session, joiners: Joiners, today: date) -> list[SuggestedNoteOut]:
    """Finds what is stuck, who owns it and what to say. One suggestion per joiner."""
    now = datetime.now(UTC)
    ids = [a.id for a in joiners]
    alerts = active_alerts(session, ids)
    last_note: dict[uuid.UUID, datetime] = {}
    for assignment_id, sent in session.execute(
        select(HrManagerNote.assignment_id, func.max(HrManagerNote.created_at))
        .where(HrManagerNote.assignment_id.in_(ids))
        .group_by(HrManagerNote.assignment_id)
    ):
        if assignment_id is not None:
            last_note[assignment_id] = sent

    found = []
    for a in joiners:
        name = a.employee.full_name.split()[0]
        late = sorted((t for t in a.tasks if is_overdue(t, today)), key=lambda t: t.due_date)
        training = [t.definition.title for t in late if t.definition.is_compliance]
        yours = [t.definition.title for t in late if waiting_on(t) == TaskParty.MANAGER]
        alert = alerts.get(a.id)
        reasons, draft = [], []
        if training:
            reasons.append(f"Mandatory training is overdue: {_join(training)}")
            draft.append(f"{_join(training)} is mandatory and overdue for {name}.")
            draft.append("Please help them set aside time for it this week.")
        if yours:
            reasons.append(f"Overdue and waiting on the manager: {_join(yours)}")
            draft.append(f"{name} is waiting on you for {_join(yours)}. Could you look at it?")
        if a.buddy_id is None:
            reasons.append("No buddy has been chosen")
            draft.append(f"{name} does not have a buddy yet. Please choose one.")
        if (
            alert is not None
            and alert.status == AlertStatus.OPEN
            and now - alert.created_at > UNATTENDED_AFTER
        ):
            days = (now - alert.created_at).days
            reasons.append(f"An alert has had no response for {days} days")
            draft.append(f"There is an open alert for {name}. A short check-in may help.")
        if reasons:
            found.append(
                SuggestedNoteOut(
                    assignment_id=a.id,
                    joiner_name=a.employee.full_name,
                    manager_id=a.manager_id,
                    manager_name=a.manager.full_name,
                    reasons=reasons,
                    draft=" ".join(draft),
                    last_note_at=last_note.get(a.id),
                )
            )
    # Joiners HR has not written about yet come first.
    return sorted(found, key=lambda n: (n.last_note_at is not None, -len(n.reasons)))


def options(session: Session) -> OptionsOut:
    managers = select(User).where(User.role == UserRole.MANAGER, User.is_active)
    return OptionsOut(
        departments=[
            ChoiceOut(id=d.id, name=d.name)
            for d in session.scalars(select(Department).order_by(Department.name))
        ],
        managers=[
            ManagerChoiceOut(id=m.id, name=m.full_name, department_id=m.department_id)
            for m in session.scalars(managers.order_by(User.full_name))
        ],
        templates=[
            TemplateChoiceOut(key=t.key, designation=t.designation)
            for t in session.scalars(select(RaciTemplate).order_by(RaciTemplate.designation))
        ],
    )
