"""What HR sees across every joiner, limited by the privacy rules in architecture.md 9.3."""

import uuid
from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, aliased

from app.core.access import Actor
from app.core.errors import NotFoundError
from app.core.settings import Settings
from app.models import (
    Department,
    Feedback,
    HrCall,
    HrManagerNote,
    OnboardingAssignment,
    PulseSurvey,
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
    EscalationKind,
    InterventionType,
    Phase,
    ReadinessBand,
    SurveyVisibility,
    TaskParty,
    TaskStatus,
    TemplateStatus,
    UserRole,
)
from app.schemas.common import Pagination
from app.schemas.hr import (
    BuddyChoiceOut,
    ChoiceOut,
    DayProgressOut,
    DepartmentOut,
    EscalationOut,
    FeedbackInsightOut,
    HrCheckInOut,
    HrJoinerDetailOut,
    HrJoinerOut,
    HrNoteSentOut,
    LateStepOut,
    ManagerChoiceOut,
    OptionsOut,
    OverviewOut,
    OwnerCountOut,
    PersonStepsOut,
    RatingReasonOut,
    RecipientOut,
    Stage,
    StageStepsOut,
    SuggestedNoteOut,
    SupportStatusOut,
    SurveyInsightOut,
    TemplateChoiceOut,
    WorkItemOut,
)
from app.schemas.joiner import PhaseProgressOut
from app.schemas.manager import SignalOut
from app.services import delays
from app.services.delays import owner_name
from app.services.journey import (
    assignment_details,
    phase_by_date,
    phase_for,
    survey_is_open,
    task_out,
)
from app.services.meetings import planned_hr_calls
from app.services.progress import (
    completion_percent,
    current_day,
    expected_percent,
    is_overdue,
    reminder_sent,
    waiting_on,
)
from app.services.risk import HrReadiness, assess, for_hr, known_to_hr
from app.services.shared import items_of
from app.services.survey_insights import Answer, named_blockers, summarise
from app.services.surveys import CHECKPOINTS
from app.services.team import COMING_UP, active_alerts, buddy_candidates, history

HISTORY_ROWS = 200
UNATTENDED_AFTER = timedelta(days=2)
PROGRESS_DAYS = 30
# Own late steps at once that mean too much to do, and when a first feedback should be there.
PILED_UP, FEEDBACK_BY_DAY = 3, 7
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


def _shared(assignment: OnboardingAssignment) -> list[PulseSurvey]:
    return [s for s in assignment.surveys if s.visibility == SurveyVisibility.SHARE_WITH_HR]


def hr_readiness(assignment: OnboardingAssignment, settings: Settings) -> HrReadiness:
    """Uses only the check-ins shared with HR, so a private one cannot be guessed from it."""
    now = datetime.now(UTC)
    return for_hr(assess(assignment.tasks, _shared(assignment), now, settings.app_timezone))


def _known(alert: RiskAlert, assignment: OnboardingAssignment) -> bool:
    return known_to_hr(alert.band, alert.signals, {str(s.id) for s in _shared(assignment)})


def _alerts(session: Session, joiners: Joiners) -> dict[uuid.UUID, RiskAlert]:
    found = active_alerts(session, [a.id for a in joiners])
    return {a.id: found[a.id] for a in joiners if a.id in found and _known(found[a.id], a)}


def _all_tasks(joiners: Joiners) -> list[TaskInstance]:
    return [t for a in joiners for t in a.tasks]


def stage_for(day: int) -> Stage:
    for last, stage in (
        (0, Stage.PRE_JOINING),
        (15, Stage.DAY_1_15),
        (30, Stage.DAY_16_30),
        (60, Stage.DAY_31_60),
        (90, Stage.DAY_61_90),
    ):
        if day <= last:
            return stage
    return Stage.AFTER_90


def _answer(survey: PulseSurvey) -> Answer:
    private = survey.visibility == SurveyVisibility.PRIVATE
    return Answer(survey.rating, private, survey.blocker_tag)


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


def _stage_steps(joiners: Joiners, today: date) -> list[StageStepsOut]:
    """How far the people in each stage are with it. Everyone is in exactly one stage."""
    people: dict[Phase, list[PersonStepsOut]] = {phase: [] for phase in Phase}
    for a in joiners:
        day = current_day(a.joining_date, today)
        now, expected = phase_for(a.tasks, day), phase_by_date(day)
        steps = next(p for p in _phases(a.tasks) if p.phase == now)
        people[now].append(
            PersonStepsOut(
                assignment_id=a.id,
                full_name=a.employee.full_name,
                completed=steps.completed,
                total=steps.total,
                current_day=day,
                expected_phase=expected if expected != now else None,
            )
        )
    return [
        StageStepsOut(
            phase=phase,
            completed=sum(p.completed for p in group),
            total=sum(p.total for p in group),
            # Whoever should have moved on comes first, then the most steps remaining.
            people=sorted(
                group,
                key=lambda p: (
                    p.expected_phase is None,
                    p.completed - p.total,
                    p.full_name.casefold(),
                ),
            ),
        )
        for phase, group in people.items()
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


def _end_of_today(settings: Settings) -> datetime:
    """Whole days, ending tonight, so the figures do not shift during the day."""
    tomorrow = settings.today() + timedelta(days=1)
    return datetime.combine(tomorrow, time(), ZoneInfo(settings.app_timezone))


def _daily_progress(joiners: Joiners, settings: Settings) -> list[DayProgressOut]:
    """Someone counts from the day their plan existed, so the line can dip when they start."""
    zone, today = ZoneInfo(settings.app_timezone), settings.today()
    plans = [
        (
            min(a.created_at.astimezone(zone).date(), *(t.due_date for t in a.tasks)),
            [
                t.completed_at.astimezone(zone).date()
                for t in a.tasks
                if t.status == TaskStatus.COMPLETED and t.completed_at is not None
            ],
            [t.due_date for t in a.tasks],
        )
        for a in joiners
        if a.tasks
    ]
    days = []
    for day in (today - timedelta(days=n) for n in range(PROGRESS_DAYS - 1, -1, -1)):
        running = [(done, due) for start, done, due in plans if start <= day]
        if running:
            total = sum(len(due) for _, due in running)
            finished = sum(d <= day for done, _ in running for d in done)
            planned = sum(d < day for _, due in running for d in due)
            days.append(
                DayProgressOut(
                    day=day,
                    percent=round(100 * finished / total),
                    planned=round(100 * planned / total),
                    joiners=len(running),
                )
            )
    return days


def _department(group: Joiners, survey_average: float | None, settings: Settings) -> DepartmentOut:
    today, tasks = settings.today(), _all_tasks(group)
    late = Counter(t.definition.phase for t in tasks if is_overdue(t, today))
    department = group[0].employee.department
    end = _end_of_today(settings)
    week = timedelta(days=7)
    return DepartmentOut(
        id=department.id,
        name=department.name,
        joiners=len(group),
        completion_percent=completion_percent(tasks),
        expected_percent=expected_percent(tasks, today),
        completed=sum(t.status == TaskStatus.COMPLETED for t in tasks),
        overdue=late.total(),
        bands=_bands(group, settings),
        slowest_phase=late.most_common(1)[0][0] if late else None,
        completed_last_7_days=_completed_between(tasks, end - week, end),
        completed_previous_7_days=_completed_between(tasks, end - 2 * week, end - week),
        reasons=delays.reasons(tasks, today),
        held_by=delays.held_by(group, today),
        daily_progress=_daily_progress(group, settings),
        survey_average=survey_average,
    )


def missed_session(task: TaskInstance, today: date) -> bool:
    """Time a manager or buddy should have spent with someone who has already joined."""
    definition = task.definition
    with_people = definition.responsible in {TaskParty.MANAGER, TaskParty.BUDDY}
    return with_people and definition.due_day > 0 and is_overdue(task, today)


def _signs(assignment: OnboardingAssignment, has_feedback: bool, today: date) -> set[BlockerTag]:
    """What in this plan could make onboarding hard. Never looks at a check-in."""
    late = [t for t in assignment.tasks if is_overdue(t, today)]
    waits = Counter(waiting_on(t) for t in late)
    signs = {
        BlockerTag.MISSING_SUPPORT: any(missed_session(t, today) for t in late),
        BlockerTag.ACCESS_DELAY: waits[TaskParty.IT] > 0,
        BlockerTag.WORKLOAD: waits[TaskParty.JOINER] >= PILED_UP,
        BlockerTag.UNCLEAR_EXPECTATIONS: not has_feedback
        and current_day(assignment.joining_date, today) > FEEDBACK_BY_DAY,
    }
    return {theme for theme, seen in signs.items() if seen}


def _reasons(
    joiners: Joiners, with_feedback: set[uuid.UUID], minimum: int, today: date
) -> list[RatingReasonOut]:
    seen = Counter(s for a in joiners for s in _signs(a, a.id in with_feedback, today))
    named = named_blockers([_answer(a.surveys[-1]) for a in joiners if a.surveys], minimum)
    found = [
        RatingReasonOut(theme=theme, named=theme in named, joiners=seen[theme])
        for theme in BlockerTag
        if theme in named or seen[theme]
    ]
    return sorted(found, key=lambda r: (not r.named, -r.joiners))


def _surveys(
    groups: dict[str, list[OnboardingAssignment]], minimum: int, reasons: list[RatingReasonOut]
) -> tuple[SurveyInsightOut, dict[str, float | None]]:
    latest = {name: [a.surveys[-1] for a in group if a.surveys] for name, group in groups.items()}
    result = summarise(
        {name: [_answer(s) for s in found] for name, found in latest.items()},
        minimum,
    )
    answers = [s for found in latest.values() for s in found]
    insight = SurveyInsightOut(
        responses=len(answers),
        min_responses=minimum,
        average=result.overall,
        reasons=reasons,
    )
    return insight, result.by_department


def overview(
    session: Session, joiners: Joiners, settings: Settings, pending: int = 0, pulse_alerts: int = 0
) -> OverviewOut:
    today, tasks, groups = settings.today(), _all_tasks(joiners), _by_department(joiners)
    given = {
        assignment_id: count
        for assignment_id, count in session.execute(
            select(Feedback.assignment_id, func.count())
            .where(Feedback.assignment_id.in_([a.id for a in joiners]))
            .group_by(Feedback.assignment_id)
        )
    }
    minimum = settings.survey_min_cohort
    surveys, averages = _surveys(groups, minimum, _reasons(joiners, set(given), minimum, today))
    owners = overdue_by_owner(joiners, today)
    return OverviewOut(
        active_joiners=len(joiners),
        completion_percent=completion_percent(tasks),
        expected_percent=expected_percent(tasks, today),
        bands=_bands(joiners, settings),
        overdue=sum(o.tasks for o in owners),
        overdue_by_owner=owners,
        without_buddy=sum(a.buddy_id is None for a in joiners),
        phases=_stage_steps(joiners, today),
        plan_phases=_phases(_all_tasks(joiners)),
        departments=sorted(
            (_department(group, averages[name], settings) for name, group in groups.items()),
            # Most late work for each joiner first, so a big department is not behind by size.
            key=lambda d: (-d.overdue / d.joiners, d.completion_percent - d.expected_percent),
        ),
        surveys=surveys,
        feedback=FeedbackInsightOut(
            given=sum(given.values()), joiners=len(given), joiners_without=len(joiners) - len(given)
        ),
        daily_progress=_daily_progress(joiners, settings),
        pulse_alerts=pulse_alerts,
        pending_escalations=pending,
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
        photo_id=assignment.employee.photo_id,
        email=assignment.employee.email,
        designation=assignment.employee.designation,
        department=assignment.employee.department.name,
        manager_id=assignment.manager_id,
        manager_name=assignment.manager.full_name,
        buddy_name=assignment.buddy.full_name if assignment.buddy else None,
        joining_date=assignment.joining_date,
        current_day=day,
        phase=phase_for(tasks, day),
        stage=stage_for(day),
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
    alerts = _alerts(session, joiners)
    rows = [joiner_row(a, alerts.get(a.id), settings) for a in joiners]
    return sorted(rows, key=lambda r: (_BAND_ORDER[r.band], -r.overdue, r.full_name))


def filter_rows(
    rows: Sequence[HrJoinerOut],
    search: str | None,
    department: str | None,
    phase: Phase | None,
    band: ReadinessBand | None,
    role: str | None = None,
    stage: Stage | None = None,
    overdue: bool | None = None,
) -> list[HrJoinerOut]:
    words = (search or "").casefold().split()

    def matches(r: HrJoinerOut) -> bool:
        text = f"{r.full_name} {r.email} {r.designation} {r.manager_name}".casefold()
        return all(w in text for w in words)

    return [
        r
        for r in rows
        if matches(r)
        and department in (None, r.department)
        and phase in (None, r.phase)
        and band in (None, r.band)
        and role in (None, r.designation)
        and stage in (None, r.stage)
        and overdue in (None, r.overdue > 0)
    ]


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


def _check_ins(assignment: OnboardingAssignment, today: date) -> list[HrCheckInOut]:
    """Which check-ins were sent. The answer is included only when it was shared with HR."""
    sent = {s.checkpoint_day: s for s in assignment.surveys}
    found = []
    for day in CHECKPOINTS:
        survey = sent.get(day)
        if survey is None:
            state: Literal["waiting", "upcoming"] = "upcoming"
            if survey_is_open(assignment, day, today):
                state = "waiting"
            found.append(
                HrCheckInOut(
                    id=None, checkpoint_day=day, state=state, visibility=None, submitted_at=None
                )
            )
            continue
        shared = survey.visibility == SurveyVisibility.SHARE_WITH_HR
        found.append(
            HrCheckInOut(
                id=survey.id,
                checkpoint_day=day,
                state="submitted",
                visibility=survey.visibility,
                submitted_at=survey.created_at,
                rating=survey.rating if shared else None,
                blocker_tag=survey.blocker_tag if shared else None,
                comment=survey.comment if shared else None,
            )
        )
    return found


def joiner_detail(
    session: Session,
    actor: Actor,
    assignment: OnboardingAssignment,
    settings: Settings,
    escalations: list[EscalationOut],
    can_write_to: list[RecipientOut],
    late: list[LateStepOut],
) -> HrJoinerDetailOut:
    alert = _alerts(session, [assignment]).get(assignment.id)
    support = session.scalars(
        select(SupportIntervention)
        .where(SupportIntervention.assignment_id == assignment.id)
        .order_by(SupportIntervention.created_at.desc())
    ).all()
    notes = _notes(session, notes_query().where(HrManagerNote.assignment_id == assignment.id))
    alerts = session.scalars(select(RiskAlert).where(RiskAlert.assignment_id == assignment.id))
    alert_ids = [a.id for a in alerts if _known(a, assignment)]
    calls = session.scalars(select(HrCall.id).where(HrCall.assignment_id == assignment.id)).all()
    titles = (
        {t.id: t.definition.title for t in assignment.tasks}
        | {assignment.id: "Onboarding plan"}
        | dict.fromkeys(alert_ids, "Alert")
        | {s.id: "Support" for s in support}
        | {n.id: "Note to manager" for n in notes}
        | dict.fromkeys(calls, "Call with HR")
        | {
            e.id: "Message to HR" if e.kind == EscalationKind.JOINER_MESSAGE else "Escalation"
            for e in escalations
        }
        | {s.id: f"Day {s.checkpoint_day} check-in" for s in assignment.surveys}
    )
    tasks = sorted(assignment.tasks, key=lambda t: t.definition.position)
    employee = assignment.employee
    return HrJoinerDetailOut(
        **joiner_row(assignment, alert, settings).model_dump(),
        phone=employee.phone,
        buddy_id=assignment.buddy_id,
        template_key=assignment.template.key,
        invite_status="activated" if employee.password_hash else employee.invite_status,
        invite_sent_at=employee.invite_sent_at,
        can_sign_in=employee.password_hash is not None,
        shared=items_of(session, actor, assignment),
        can_share_files=settings.can_store_files,
        call=planned_hr_calls(session, [assignment.id]).get(assignment.id),
        check_ins=_check_ins(assignment, settings.today()),
        escalations=escalations,
        can_write_to=can_write_to,
        tasks=[task_out(t, actor, settings.today(), exceptions=True) for t in tasks],
        late=late,
        feedback_count=session.scalar(
            select(func.count()).where(Feedback.assignment_id == assignment.id)
        )
        or 0,
        support=[
            SupportStatusOut(
                id=s.id,
                type=s.type,
                status=s.status,
                scheduled_at=s.scheduled_at,
                created_at=s.created_at,
                message=s.message if s.type == InterventionType.ESCALATION else None,
            )
            for s in support
        ],
        notes=notes,
        history=history(session, titles, HISTORY_ROWS),
    )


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
                    owner_name=owner_name(owner, assignment),
                    is_compliance=task.definition.is_compliance,
                    due_date=task.due_date,
                    is_overdue=is_overdue(task, today),
                    cause=delays.cause_of(task, today),
                    reminded_at=reminder_sent(task),
                    for_hr=owner in HR_PARTIES,
                )
            )
    return sorted(items, key=lambda i: (i.due_date, i.joiner_name, i.title))


def _join(titles: Sequence[str]) -> str:
    return " and ".join(filter(None, [", ".join(titles[:-1]), titles[-1]]))


def unanswered_alerts(session: Session, joiners: Joiners) -> dict[uuid.UUID, int]:
    """How many days each alert has waited for its manager, once that is too long."""
    now = datetime.now(UTC)
    return {
        assignment_id: (now - alert.created_at).days
        for assignment_id, alert in _alerts(session, joiners).items()
        if alert.status == AlertStatus.OPEN and now - alert.created_at > UNATTENDED_AFTER
    }


def suggested_notes(session: Session, joiners: Joiners, today: date) -> list[SuggestedNoteOut]:
    """Finds what is stuck, who owns it and what to say. One suggestion per joiner."""
    ids = [a.id for a in joiners]
    unanswered = unanswered_alerts(session, joiners)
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
        # Only what waits on this manager. Everyone else is told about their own part.
        yours = [t.definition.title for t in late if waiting_on(t) == TaskParty.MANAGER]
        reasons, draft = [], []
        if yours:
            reasons.append(f"Overdue and waiting on the manager: {_join(yours)}")
            draft.append(f"{name} is waiting on you for {_join(yours)}. Could you look at it?")
        if a.buddy_id is None:
            reasons.append("No buddy has been chosen")
            draft.append(f"{name} does not have a buddy yet. Please choose one.")
        if days := unanswered.get(a.id):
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
    counts = session.execute(
        select(OnboardingAssignment.buddy_id, func.count())
        .where(OnboardingAssignment.status == AssignmentStatus.ACTIVE)
        .group_by(OnboardingAssignment.buddy_id)
    )
    supporting = {buddy_id: count for buddy_id, count in counts}
    return OptionsOut(
        departments=[
            ChoiceOut(id=d.id, name=d.name)
            for d in session.scalars(select(Department).order_by(Department.name))
        ],
        managers=[
            ManagerChoiceOut(id=m.id, name=m.full_name, department_id=m.department_id)
            for m in session.scalars(managers.order_by(User.full_name))
        ],
        buddies=[
            BuddyChoiceOut(
                id=b.id,
                name=b.full_name,
                department_id=b.department_id,
                designation=b.designation,
                supporting=supporting.get(b.id, 0),
            )
            for b in session.scalars(buddy_candidates().order_by(User.full_name))
        ],
        templates=[
            TemplateChoiceOut(key=t.key, designation=t.designation)
            for t in session.scalars(
                select(RaciTemplate)
                .where(RaciTemplate.status == TemplateStatus.PUBLISHED)
                .order_by(RaciTemplate.designation)
            )
        ],
    )
