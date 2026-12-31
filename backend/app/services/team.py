"""What a manager sees: their joiners, what needs them, alerts and HR notes."""

import uuid
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, aliased
from sqlalchemy.orm.attributes import set_committed_value

from app.core.access import Actor
from app.core.errors import ForbiddenError
from app.core.settings import Settings
from app.models import (
    AuditLog,
    Department,
    Feedback,
    HrManagerNote,
    JourneyReview,
    OnboardingAssignment,
    PulseSurvey,
    RiskAlert,
    SupportIntervention,
    TaskInstance,
    User,
)
from app.models.enums import (
    AlertStatus,
    AssignmentStatus,
    InterventionStatus,
    InterventionType,
    ReadinessBand,
    SurveyVisibility,
    TaskParty,
    TaskStatus,
    UserRole,
)
from app.schemas.common import Pagination
from app.schemas.manager import (
    ActionItemOut,
    AlertOut,
    BuddyOptionOut,
    HistoryOut,
    JoinerCardOut,
    JoinerDetailOut,
    ManagerFeedbackOut,
    ManagerInterventionOut,
    ManagerNoteOut,
    NextMeetingOut,
    NextStepOut,
    SignalOut,
    SurveyAnswerOut,
    TeamFiguresOut,
)
from app.services.alerts import sync_alerts
from app.services.journey import assignment_details, phase_for, task_out
from app.services.links import ask_for_links
from app.services.progress import (
    asked_givers,
    completion_percent,
    current_day,
    due_date_for,
    expected_percent,
    is_overdue,
    needs_time,
    reminder_sent,
    session_is_ahead,
    to_confirm,
    to_give,
    waiting_on,
)
from app.services.risk import Readiness, SignalCode, assess
from app.services.shared import items_of
from app.services.support import intervention_out

COMING_UP = timedelta(days=7)
# Check-ins on these days show how someone is doing, so a talk should happen around then.
ONE_ON_ONE_DAYS = (15, 30)
PLAN_BEFORE = timedelta(days=3)
STOP_ASKING = timedelta(days=10)
REVIEW_DAY = 90
HISTORY_ROWS = 50
HISTORY_TYPES = (
    "task",
    "assignment",
    "risk_alert",
    "intervention",
    "hr_note",
    "escalation",
    "hr_call",
    "survey",
)
_BAND_ORDER = {ReadinessBand.DELAYED: 0, ReadinessBand.AT_RISK: 1, ReadinessBand.ON_TRACK: 2}


def managed(actor: Actor) -> Select[OnboardingAssignment]:
    return select(OnboardingAssignment).where(
        OnboardingAssignment.manager_id == actor.id,
        OnboardingAssignment.status == AssignmentStatus.ACTIVE,
    )


def managed_joiner(
    session: Session, actor: Actor, assignment_id: uuid.UUID, *, lock: bool = False
) -> OnboardingAssignment:
    query = managed(actor).where(OnboardingAssignment.id == assignment_id)
    # Locking first, then loading, avoids locking the joined rows as well.
    if lock:
        session.execute(query.with_only_columns(OnboardingAssignment.id).with_for_update())
    found = session.scalar(
        query.options(*assignment_details()).execution_options(populate_existing=lock)
    )
    if found is None:
        # Same answer for "missing" and "not yours", so ids cannot be probed.
        raise ForbiddenError("This joiner is not on your team.")
    return found


def team(session: Session, actor: Actor) -> Sequence[OnboardingAssignment]:
    query = managed(actor).options(*assignment_details())
    order = (OnboardingAssignment.joining_date.desc(), OnboardingAssignment.id)
    return session.scalars(query.order_by(*order)).all()


def manager_steps(assignment: OnboardingAssignment) -> list[TaskInstance]:
    """The steps a manager may follow up on. Check-ins are between the joiner and HR."""
    return [t for t in assignment.tasks if t.definition.survey_checkpoint is None]


def _manager_view(assignment: OnboardingAssignment) -> list[TaskInstance]:
    """The plan as the manager sees it, in order.

    Check-in steps look unanswered when the answer is confidential. So such an answer changes
    nothing here: not the step, the progress figure or the history.
    """
    answered = {s.checkpoint_day for s in _known_surveys(assignment)}
    shown = []
    for task in sorted(assignment.tasks, key=lambda t: t.definition.position):
        checkpoint = task.definition.survey_checkpoint
        if checkpoint is not None and checkpoint not in answered:
            # A plain copy that never joins the session, so nothing here can be saved.
            copy = TaskInstance(
                id=task.id,
                assignment_id=task.assignment_id,
                template_task_id=task.template_task_id,
                status=TaskStatus.NOT_STARTED,
                due_date=task.due_date,
                rework_count=0,
            )
            set_committed_value(copy, "definition", task.definition)
            set_committed_value(copy, "assignment", assignment)
            task = copy
        shown.append(task)
    return shown


def _known_surveys(assignment: OnboardingAssignment) -> list[PulseSurvey]:
    """The check-ins a manager may know were sent. A confidential one is not among them."""
    return [s for s in assignment.surveys if s.visibility != SurveyVisibility.HR_CONFIDENTIAL]


def _survey_out(survey: PulseSurvey) -> SurveyAnswerOut:
    """What was said is included only if the joiner shared it."""
    shared = survey.visibility == SurveyVisibility.SHARE_WITH_HR
    return SurveyAnswerOut(
        checkpoint_day=survey.checkpoint_day,
        created_at=survey.created_at,
        rating=survey.rating if shared else None,
        blocker_tag=survey.blocker_tag if shared else None,
        comment=survey.comment if shared else None,
    )


def readiness_of(assignment: OnboardingAssignment, settings: Settings) -> Readiness:
    now = datetime.now(UTC)
    return assess(assignment.tasks, assignment.surveys, now, settings.app_timezone)


def active_alerts(session: Session, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, RiskAlert]:
    rows = session.scalars(
        select(RiskAlert).where(
            RiskAlert.assignment_id.in_(list(ids)), RiskAlert.status != AlertStatus.RESOLVED
        )
    )
    return {alert.assignment_id: alert for alert in rows}


def refresh_alerts(
    session: Session, joiners: Sequence[OnboardingAssignment], settings: Settings
) -> bool:
    """Tasks become overdue as days pass, without anyone changing them.

    So alerts and link requests are brought up to date when a manager or HR looks. Safe to
    repeat: it writes only when something is different, and says whether it did.
    """
    updated = ask_for_links(session, joiners, settings.today())
    behind = []
    alerts = active_alerts(session, [a.id for a in joiners])
    for assignment in joiners:
        readiness = readiness_of(assignment, settings)
        alert = alerts.get(assignment.id)
        if alert is None:
            changed = readiness.needs_alert
        else:
            signals = [s.as_json() for s in readiness.signals]
            changed = (alert.band, alert.signals) != (readiness.band, signals)
        if changed:
            behind.append((assignment, readiness))
    if sync_alerts(session, behind, datetime.now(UTC)):
        updated = True
    if updated or behind:
        session.commit()
    return updated


def signal_out(
    code: SignalCode, detail: str, evidence_ids: Iterable[str], tasks: Sequence[TaskInstance]
) -> SignalOut:
    by_id = {str(t.id): t for t in tasks}
    found = [by_id[x] for x in evidence_ids if x in by_id]
    return SignalOut(
        code=code,
        detail=detail,
        tasks=[t.definition.title for t in found],
        task_ids=[t.id for t in found],
    )


def _signals(assignment: OnboardingAssignment, readiness: Readiness) -> list[SignalOut]:
    return [
        signal_out(s.code, s.detail, s.evidence_ids, assignment.tasks) for s in readiness.signals
    ]


def joiner_card(
    assignment: OnboardingAssignment, alert: RiskAlert | None, settings: Settings
) -> JoinerCardOut:
    today = settings.today()
    readiness = readiness_of(assignment, settings)
    late = [waiting_on(t) for t in manager_steps(assignment) if is_overdue(t, today)]
    mine = late.count(TaskParty.JOINER)
    day = current_day(assignment.joining_date, today)
    return JoinerCardOut(
        assignment_id=assignment.id,
        full_name=assignment.employee.full_name,
        designation=assignment.employee.designation,
        joining_date=assignment.joining_date,
        current_day=day,
        phase=phase_for(assignment.tasks, day),
        completion_percent=completion_percent(_manager_view(assignment)),
        expected_percent=expected_percent(assignment.tasks, today),
        band=readiness.band,
        signals=_signals(assignment, readiness),
        overdue_joiner=mine,
        overdue_others=len(late) - mine,
        overdue_you=late.count(TaskParty.MANAGER),
        next_steps=next_steps(assignment, readiness, settings),
        buddy_name=assignment.buddy.full_name if assignment.buddy else None,
        alert_status=alert.status if alert else None,
    )


def list_joiners(
    session: Session, actor: Actor, settings: Settings, limit: int, offset: int
) -> tuple[list[JoinerCardOut], Pagination]:
    """Those who most need attention come first."""
    joiners = team(session, actor)
    alerts = active_alerts(session, [a.id for a in joiners])
    cards = [joiner_card(a, alerts.get(a.id), settings) for a in joiners]
    cards.sort(key=lambda c: (_BAND_ORDER[c.band], -c.overdue_joiner - c.overdue_others))
    page = Pagination(limit=limit, offset=offset, total=len(cards))
    return cards[offset : offset + limit], page


def _named(tasks: Sequence[TaskInstance]) -> tuple[str, list[str]]:
    """The titles as part of a sentence, and which of them it holds."""
    titles = [t.definition.title for t in tasks]
    shown, more = titles[:3], len(titles) - 3
    if more > 0:
        return f"{', '.join(shown)} and {more} more", shown
    return shown[0] if len(shown) == 1 else f"{', '.join(shown[:-1])} and {shown[-1]}", shown


def _own_step(task: TaskInstance, today: date) -> NextStepOut:
    title = task.definition.title
    action = _action(task, today)
    kind = action.kind if action else "task"
    verb, text = {
        "review": ("Review", f"Review {title}"),
        "link": ("Give", f"Give what is needed for {title}"),
        "session": ("Set", f"Set a time for {title}"),
        "held": ("Mark", f"Mark {title} as done, if it took place"),
    }.get(kind, ("Finish", f"Finish {title}"))
    return NextStepOut(text=text, verb=verb, titles=[title], task_id=task.id)


def next_steps(
    assignment: OnboardingAssignment, readiness: Readiness, settings: Settings
) -> list[NextStepOut]:
    """What the manager can do for this joiner now, most useful first. Rules decide, not AI.

    First what only the manager can do, then who they can move, and last what comes up soon.
    """
    today, timezone = settings.today(), ZoneInfo(settings.app_timezone)
    steps = sorted(manager_steps(assignment), key=lambda t: (t.due_date, t.definition.position))
    own = [t for t in steps if needs_manager_now(t, today)]
    # A joiner who waits for a review or a link cannot go on. A shared step can also be moved by
    # someone else, so it comes after the manager's own.
    own.sort(
        key=lambda t: (
            t.status != TaskStatus.SUBMITTED and TaskParty.MANAGER not in asked_givers(t),
            waiting_on(t) != TaskParty.MANAGER,
        )
    )
    late: dict[TaskParty | None, list[TaskInstance]] = {}
    # Mandatory training is named first.
    for task in sorted(steps, key=lambda t: not t.definition.is_compliance):
        if not is_overdue(task, today) or task in own or session_is_ahead(task):
            continue
        reminded = reminder_sent(task)
        if reminded is None or reminded.astimezone(timezone).date() != today:
            late.setdefault(waiting_on(task), []).append(task)

    found = [_own_step(t, today) for t in own if is_overdue(t, today)]
    if assignment.buddy_id is None:
        found.append(NextStepOut(text="Choose a buddy", verb="Choose", opens="buddy"))

    def remind(party: TaskParty, words: str) -> None:
        if tasks := late.get(party):
            names, titles = _named(tasks)
            verb = "is" if len(tasks) == 1 else "are"
            text = words.format(names=names, verb=verb)
            found.append(NextStepOut(text=text, verb="Remind", titles=titles, task_id=tasks[0].id))

    remind(TaskParty.HR, "Remind HR about {names}")
    if tasks := late.get(TaskParty.JOINER):
        names, titles = _named(tasks)
        text = f"Talk with them about {names}"
        found.append(NextStepOut(text=text, verb="Talk", titles=titles, opens="one_on_one"))
    # IT does not sign in, so HR looks after its work.
    remind(TaskParty.IT, "Remind HR that {names} {verb} waiting on IT support")
    remind(TaskParty.BUDDY, "Remind their buddy about {names}")
    found += [_own_step(t, today) for t in own if not is_overdue(t, today)]
    if not found and readiness.needs_alert:
        text = "Talk with them about how things are going"
        found.append(NextStepOut(text=text, verb="Talk", opens="one_on_one"))
    return found


def _must_set_time(task: TaskInstance, today: date) -> bool:
    return task.definition.accountable == TaskParty.MANAGER and needs_time(task, today)


def needs_manager_now(task: TaskInstance, today: date) -> bool:
    """Waiting on the manager, and not just a later step that has yet to come up."""
    if _must_set_time(task, today) or TaskParty.MANAGER in asked_givers(task):
        return True
    if waiting_on(task) != TaskParty.MANAGER or session_is_ahead(task):
        return False
    if to_confirm(task):
        return True
    return task.status != TaskStatus.NOT_STARTED or task.due_date <= today + COMING_UP


def _action(task: TaskInstance, today: date) -> ActionItemOut | None:
    if not needs_manager_now(task, today):
        return None
    kind: str = "task"
    if task.status == TaskStatus.SUBMITTED:
        kind = "review"
    elif TaskParty.MANAGER in asked_givers(task):
        kind = "link"
    elif _must_set_time(task, today):
        kind = "session"
    elif to_confirm(task):
        kind = "held"
    return ActionItemOut.model_validate(
        {
            "kind": kind,
            "assignment_id": task.assignment_id,
            "joiner_name": task.assignment.employee.full_name,
            "task_id": task.id,
            "title": task.definition.title,
            "missing": [
                m["title"] for m in to_give(task) if m["given_by"] == TaskParty.MANAGER.value
            ]
            if kind == "link"
            else [],
            "due_date": task.due_date,
            "is_overdue": is_overdue(task, today),
        }
    )


def _one_on_ones(
    session: Session, joiners: Sequence[OnboardingAssignment]
) -> dict[uuid.UUID, list[SupportIntervention]]:
    found: dict[uuid.UUID, list[SupportIntervention]] = {a.id: [] for a in joiners}
    rows = session.scalars(
        select(SupportIntervention)
        .where(
            SupportIntervention.assignment_id.in_(list(found)),
            SupportIntervention.type == InterventionType.ONE_ON_ONE,
        )
        .order_by(SupportIntervention.scheduled_at, SupportIntervention.id)
    )
    for item in rows:
        found[item.assignment_id].append(item)
    return found


def figures(session: Session, actor: Actor, settings: Settings) -> TeamFiguresOut:
    """The whole team in three numbers. Only this manager's joiners are counted."""
    joiners, today, now = team(session, actor), settings.today(), datetime.now(UTC)
    done = [completion_percent(_manager_view(a)) for a in joiners]
    names = {a.id: a.employee.full_name for a in joiners}
    planned = sorted(
        (item.scheduled_at, item.assignment_id)
        for items in _one_on_ones(session, joiners).values()
        for item in items
        if item.scheduled_at is not None
        and item.scheduled_at > now
        and item.status != InterventionStatus.COMPLETED
    )
    return TeamFiguresOut(
        joiners=len(joiners),
        average_progress=round(sum(done) / len(done)) if done else None,
        overdue=sum(is_overdue(t, today) for a in joiners for t in manager_steps(a)),
        upcoming_one_on_ones=len(planned),
        next_one_on_one=NextMeetingOut(
            scheduled_at=planned[0][0],
            assignment_id=planned[0][1],
            joiner_name=names[planned[0][1]],
        )
        if planned
        else None,
    )


def _one_on_one_actions(
    assignment: OnboardingAssignment, items: list[SupportIntervention], settings: Settings
) -> list[ActionItemOut]:
    """1:1s to plan around Day 15 and Day 30, and past ones nobody has marked as done."""
    today, now = settings.today(), datetime.now(UTC)
    timezone = ZoneInfo(settings.app_timezone)
    held = [(i, (i.scheduled_at or i.created_at).astimezone(timezone).date()) for i in items]

    def action(
        kind: Literal["plan_one_on_one", "finish_one_on_one"],
        title: str,
        due: date,
        support_id: uuid.UUID | None = None,
    ) -> ActionItemOut:
        return ActionItemOut(
            kind=kind,
            assignment_id=assignment.id,
            joiner_name=assignment.employee.full_name,
            task_id=None,
            title=title,
            due_date=due,
            is_overdue=due < today,
            support_id=support_id,
        )

    found = [
        action("finish_one_on_one", "One-to-one: did it happen?", day, item.id)
        for item, day in held
        if item.status != InterventionStatus.COMPLETED
        and item.scheduled_at is not None
        and item.scheduled_at <= now
    ]
    for milestone in ONE_ON_ONE_DAYS:
        due = due_date_for(assignment.joining_date, milestone)
        # A talk shortly before counts. Long after, asking for it again would not help anyone.
        is_time = due - PLAN_BEFORE <= today <= due + STOP_ASKING
        if is_time and not any(day >= due - COMING_UP for _, day in held):
            found.append(action("plan_one_on_one", f"Plan the Day {milestone} one-to-one", due))
    return found


def review_is_open(assignment: OnboardingAssignment, today: date) -> bool:
    return current_day(assignment.joining_date, today) >= REVIEW_DAY


def _reviews_to_write(
    session: Session, joiners: Sequence[OnboardingAssignment], today: date
) -> list[ActionItemOut]:
    over = {a.id: a for a in joiners if review_is_open(a, today)}
    if not over:
        return []
    written = select(JourneyReview.assignment_id).where(JourneyReview.assignment_id.in_(over))
    for assignment_id in session.scalars(written):
        del over[assignment_id]
    return [
        ActionItemOut(
            kind="write_review",
            assignment_id=a.id,
            joiner_name=a.employee.full_name,
            task_id=None,
            title="Write the 90-day review",
            due_date=(due := due_date_for(a.joining_date, REVIEW_DAY) + COMING_UP),
            is_overdue=due < today,
        )
        for a in over.values()
    ]


def list_actions(session: Session, actor: Actor, settings: Settings) -> list[ActionItemOut]:
    """Everything waiting on this manager, oldest first."""
    joiners, today = team(session, actor), settings.today()
    items = _reviews_to_write(session, joiners, today)
    meetings = _one_on_ones(session, joiners)
    for assignment in joiners:
        items += _one_on_one_actions(assignment, meetings[assignment.id], settings)
        if assignment.buddy_id is None:
            items.append(
                ActionItemOut(
                    kind="assign_buddy",
                    assignment_id=assignment.id,
                    joiner_name=assignment.employee.full_name,
                    task_id=None,
                    title="Choose a buddy",
                    due_date=None,
                    is_overdue=False,
                )
            )
        items += [item for t in assignment.tasks if (item := _action(t, today))]
    # Joiners who cannot go on come first: they wait for a link or a review. Then the oldest work.
    # Something without a date, such as a missing buddy, counts as due today.
    return sorted(items, key=lambda i: (i.kind not in ("link", "review"), i.due_date or today))


def _alert_out(alert: RiskAlert, assignment: OnboardingAssignment) -> AlertOut:
    return AlertOut(
        id=alert.id,
        assignment_id=assignment.id,
        joiner_name=assignment.employee.full_name,
        band=alert.band,
        status=alert.status,
        signals=[
            signal_out(s["code"], s["detail"], s["evidence_ids"], assignment.tasks)
            for s in alert.signals
        ],
        created_at=alert.created_at,
        resolution_note=alert.resolution_note,
        resolved_at=alert.resolved_at,
    )


def list_alerts(
    session: Session, actor: Actor, limit: int, offset: int
) -> tuple[list[AlertOut], Pagination]:
    """Active alerts first, then resolved ones, newest first."""
    joiners = {a.id: a for a in team(session, actor)}
    query = select(RiskAlert).where(RiskAlert.assignment_id.in_(list(joiners)))
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.scalars(
        query.order_by(
            RiskAlert.status == AlertStatus.RESOLVED, RiskAlert.created_at.desc(), RiskAlert.id
        )
        .limit(limit)
        .offset(offset)
    )
    alerts = [_alert_out(alert, joiners[alert.assignment_id]) for alert in rows]
    return alerts, Pagination(limit=limit, offset=offset, total=total)


def history(
    session: Session, titles: dict[uuid.UUID, str], rows: int = HISTORY_ROWS
) -> list[HistoryOut]:
    """Audit entries about these records, newest first. `titles` names each one."""
    found = session.execute(
        select(AuditLog, User.full_name)
        .outerjoin(User, User.id == AuditLog.actor_id)
        .where(
            AuditLog.entity_type.in_(HISTORY_TYPES),
            AuditLog.entity_id.in_(list(titles)),
            AuditLog.action != "note",  # HR may know that a 1:1 took place, but not of any notes.
        )
        .order_by(AuditLog.created_at.desc())
        .limit(rows)
    )
    return [
        HistoryOut(
            id=log.id,
            at=log.created_at,
            who=name or "System",
            role=log.actor_role,
            action=log.action,
            task_title=titles[log.entity_id],
            status_before=(log.before or {}).get("status"),
            status_after=(log.after or {}).get("status"),
            reason=log.reason,
        )
        for log, name in found
    ]


def _feedback(session: Session, assignment: OnboardingAssignment) -> list[ManagerFeedbackOut]:
    rows = session.execute(
        select(Feedback, User.full_name)
        .join(User, User.id == Feedback.author_id)
        .where(Feedback.assignment_id == assignment.id)
        .order_by(Feedback.created_at.desc())
    )
    return [
        ManagerFeedbackOut(
            id=f.id,
            task_id=f.task_id,
            author_name=name,
            body=f.body,
            rating=f.rating,
            created_at=f.created_at,
            shared_with_joiner=f.shared_with_joiner,
        )
        for f, name in rows
    ]


def _support_out(item: SupportIntervention, actor: Actor) -> ManagerInterventionOut:
    mine = item.created_by == actor.id
    return ManagerInterventionOut(
        **intervention_out(item).model_dump(),
        private_note=item.private_note if mine else None,
        can_write_note=mine and item.type == InterventionType.ONE_ON_ONE,
    )


def joiner_detail(
    session: Session, actor: Actor, assignment_id: uuid.UUID, settings: Settings
) -> JoinerDetailOut:
    assignment = managed_joiner(session, actor, assignment_id)
    alert = active_alerts(session, [assignment.id]).get(assignment.id)
    interventions = session.scalars(
        select(SupportIntervention)
        .where(SupportIntervention.assignment_id == assignment.id)
        .order_by(SupportIntervention.created_at.desc())
    )
    feedback = _feedback(session, assignment)
    shown = _manager_view(assignment)
    tasks = [task_out(t, actor, settings.today(), feedback, exceptions=True) for t in shown]
    answered = {t.id for t in tasks if t.survey_checkpoint is None or t.status != "not_started"}
    return JoinerDetailOut(
        **joiner_card(assignment, alert, settings).model_dump(),
        email=assignment.employee.email,
        department=assignment.employee.department.name,
        # A late check-in is not the manager's to chase.
        tasks=[
            t.model_copy(update={"is_overdue": False}) if t.survey_checkpoint else t for t in tasks
        ],
        shared=items_of(session, actor, assignment),
        can_share_files=settings.can_store_files,
        alert=_alert_out(alert, assignment) if alert else None,
        surveys=[_survey_out(s) for s in reversed(_known_surveys(assignment))],
        feedback=feedback,
        interventions=[_support_out(i, actor) for i in interventions],
        # Task events only; the full audit log belongs to HR.
        history=history(session, {t.id: t.title for t in tasks if t.id in answered}),
    )


def buddy_candidates() -> Select[User]:
    """Active employees who are not being onboarded themselves."""
    onboarding = select(OnboardingAssignment.employee_id).where(
        OnboardingAssignment.status == AssignmentStatus.ACTIVE
    )
    return select(User).where(
        User.is_active, User.role == UserRole.EMPLOYEE, User.id.not_in(onboarding)
    )


def can_be_buddy(session: Session, user_id: uuid.UUID) -> bool:
    return session.scalar(buddy_candidates().where(User.id == user_id)) is not None


def buddy_options(
    session: Session, actor: Actor, assignment_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[BuddyOptionOut], Pagination]:
    """People from the joiner's own department come first."""
    assignment = managed_joiner(session, actor, assignment_id)
    supported = aliased(OnboardingAssignment)
    supporting = (
        select(func.count())
        .where(supported.buddy_id == User.id, supported.status == AssignmentStatus.ACTIVE)
        .correlate(User)
        .scalar_subquery()
    )
    candidates = buddy_candidates()
    total = session.scalar(select(func.count()).select_from(candidates.subquery())) or 0
    rows = session.execute(
        candidates.join(Department, Department.id == User.department_id)
        .add_columns(Department.name, supporting)
        .order_by(User.department_id != assignment.employee.department_id, User.full_name, User.id)
        .limit(limit)
        .offset(offset)
    )
    options = [
        BuddyOptionOut(
            id=user.id,
            full_name=user.full_name,
            designation=user.designation,
            department=department,
            supporting=count,
        )
        for user, department, count in rows
    ]
    return options, Pagination(limit=limit, offset=offset, total=total)


def list_notes(
    session: Session, actor: Actor, limit: int, offset: int
) -> tuple[list[ManagerNoteOut], Pagination]:
    author, joiner = aliased(User), aliased(User)
    mine = HrManagerNote.manager_id == actor.id
    total = session.scalar(select(func.count()).select_from(HrManagerNote).where(mine)) or 0
    rows = session.execute(
        select(HrManagerNote, author.full_name, joiner.full_name)
        .join(author, author.id == HrManagerNote.author_id)
        .outerjoin(OnboardingAssignment, OnboardingAssignment.id == HrManagerNote.assignment_id)
        .outerjoin(joiner, joiner.id == OnboardingAssignment.employee_id)
        .where(mine)
        .order_by(HrManagerNote.created_at.desc(), HrManagerNote.id)
        .limit(limit)
        .offset(offset)
    )
    notes = [
        ManagerNoteOut(
            id=note.id,
            author_name=author_name,
            joiner_name=joiner_name,
            body=note.body,
            shared_with_joiner=note.shared_with_joiner,
            created_at=note.created_at,
            read=note.manager_read_at is not None,
        )
        for note, author_name, joiner_name in rows
    ]
    return notes, Pagination(limit=limit, offset=offset, total=total)
