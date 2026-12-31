"""Builds what the joiner sees. Every field here is allowed by the access matrix."""

from collections.abc import Iterable, Sequence
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload
from sqlalchemy.sql.base import ExecutableOption

from app.core.access import (
    Actor,
    Relationship,
    TaskAction,
    acts_for,
    allowed_task_actions,
    can_add_files,
    can_give,
    can_open_files,
    can_open_shared,
    can_view_task,
    relationship_to,
)
from app.core.errors import NotFoundError
from app.core.settings import get_settings
from app.models import (
    CompanySettings,
    Feedback,
    OnboardingAssignment,
    Resource,
    SharedItem,
    TaskInstance,
    TemplateTask,
    User,
)
from app.models.enums import Phase, TaskParty, TaskStatus
from app.schemas.joiner import (
    ContactOut,
    DocumentOut,
    FocusOut,
    JourneyOut,
    MaterialOut,
    Pace,
    PapersNoticeOut,
    PersonCardOut,
    PhaseProgressOut,
    ResourceOut,
    SessionOut,
    SharedFeedbackOut,
    SharedItemOut,
    SubmissionOut,
    TaskOut,
)
from app.services.links import ask_for_links
from app.services.meetings import upcoming
from app.services.progress import (
    completion_percent,
    confirmed_by,
    current_day,
    due_date_for,
    expected_percent,
    is_overdue,
    reminder_sent,
    session_is_ahead,
    to_give,
    waiting_on,
)

# Shown to managers and HR only; joiners never need them.
EXCEPTION_ACTIONS = {TaskAction.OVERRIDE, TaskAction.EXTEND}


def assignment_details() -> tuple[ExecutableOption, ...]:
    """Loads a joiner with everything the screens need in a fixed number of queries."""
    task = selectinload(OnboardingAssignment.tasks).selectinload(TaskInstance.definition)
    return (
        selectinload(OnboardingAssignment.tasks).selectinload(TaskInstance.shared),
        selectinload(OnboardingAssignment.tasks).selectinload(TaskInstance.documents),
        task.joinedload(TemplateTask.resource),
        joinedload(OnboardingAssignment.employee).joinedload(User.department),
        joinedload(OnboardingAssignment.manager),
        joinedload(OnboardingAssignment.buddy),
        selectinload(OnboardingAssignment.surveys),
    )


def own_assignment(session: Session, actor: Actor) -> OnboardingAssignment:
    assignment = session.scalar(
        select(OnboardingAssignment)
        .where(OnboardingAssignment.employee_id == actor.id)
        .order_by(OnboardingAssignment.created_at.desc())
        .limit(1)
        .options(*assignment_details())
    )
    if assignment is None:
        raise NotFoundError("You do not have an onboarding plan.")
    return assignment


def shared_feedback(session: Session, assignment: OnboardingAssignment) -> list[SharedFeedbackOut]:
    """Only feedback the manager chose to share."""
    rows = session.execute(
        select(Feedback, User.full_name)
        .join(User, User.id == Feedback.author_id)
        .where(Feedback.assignment_id == assignment.id, Feedback.shared_with_joiner)
        .order_by(Feedback.created_at.desc())
    )
    return [
        SharedFeedbackOut(
            id=f.id,
            task_id=f.task_id,
            author_name=name,
            body=f.body,
            rating=f.rating,
            created_at=f.created_at,
        )
        for f, name in rows
    ]


def resource_out(resource: Resource) -> ResourceOut:
    return ResourceOut(
        id=resource.id,
        title=resource.title,
        kind=resource.kind,
        content=resource.content,
        url=resource.url,
    )


def _contacts(task: TaskInstance) -> list[ContactOut]:
    """Who can help, most useful first."""
    assignment, definition = task.assignment, task.definition
    contacts = []
    if TaskParty.IT == definition.responsible:
        contacts.append(ContactOut(relation="it", name="IT support"))
    if TaskParty.HR in {definition.responsible, definition.accountable}:
        contacts.append(ContactOut(relation="hr", name="HR team"))
    else:
        if assignment.buddy is not None:
            contacts.append(ContactOut(relation="buddy", name=assignment.buddy.full_name))
        contacts.append(ContactOut(relation="manager", name=assignment.manager.full_name))
    return contacts


def _submission(task: TaskInstance, actor: Actor) -> SubmissionOut | None:
    """Only for the person who did the work and whoever approves it."""
    relationship = relationship_to(actor, task.assignment)
    only_files = task.submitted_at is not None and task.documents
    if relationship is None or (task.submission_note is None and not only_files):
        return None
    parties = acts_for(relationship, task.assignment)
    if not parties & {task.definition.responsible, task.definition.accountable}:
        return None
    return SubmissionOut(
        note=task.submission_note, link=task.submission_link, submitted_at=task.submitted_at
    )


def _documents(task: TaskInstance, actor: Actor) -> list[DocumentOut]:
    if not can_open_files(actor, task):
        return []
    return [
        DocumentOut(
            id=d.id,
            name=d.name,
            file_name=d.file_name,
            size_bytes=d.size_bytes,
            created_at=d.created_at,
            deleted_at=d.deleted_at,
        )
        for d in task.documents
    ]


def person_card(user: User) -> PersonCardOut:
    return PersonCardOut(full_name=user.full_name, designation=user.designation, email=user.email)


def shared_out(item: SharedItem, task_title: str | None) -> SharedItemOut:
    return SharedItemOut(
        id=item.id,
        kind=item.kind,
        title=item.title,
        url=item.url,
        file_name=item.file_name,
        size_bytes=item.size_bytes,
        created_at=item.created_at,
        task_id=item.task_id,
        task_title=task_title,
    )


def _shared(task: TaskInstance, actor: Actor) -> list[SharedItemOut]:
    """Between the joiner, their manager and HR. A buddy does not see it."""
    return [
        shared_out(item, task.definition.title)
        for item in task.shared
        if can_open_shared(actor, task.assignment, task, item)
    ]


def _materials(task: TaskInstance, actor: Actor) -> list[MaterialOut]:
    if relationship_to(actor, task.assignment) is Relationship.BUDDY:
        return []
    missing = {m["title"] for m in to_give(task)}
    return [
        MaterialOut(
            title=m["title"],
            given_by=m["given_by"],
            url=m.get("url"),
            file_id=m.get("file_id"),
            file_name=m.get("file_name"),
            size_bytes=m.get("size_bytes"),
            given=m["title"] not in missing,
            can_give=can_give(actor, task, m["title"]),
        )
        for m in task.definition.materials
    ]


def task_out(
    task: TaskInstance,
    actor: Actor,
    today: date,
    feedback: Sequence[SharedFeedbackOut] = (),
    *,
    exceptions: bool = False,
) -> TaskOut:
    definition = task.definition
    return TaskOut(
        id=task.id,
        title=definition.title,
        summary=definition.summary,
        steps=definition.steps,
        phase=definition.phase,
        status=task.status,
        due_date=task.due_date,
        due_day=definition.due_day,
        completed_at=task.completed_at,
        is_overdue=is_overdue(task, today),
        is_compliance=definition.is_compliance,
        requires_review=definition.requires_review,
        survey_checkpoint=definition.survey_checkpoint,
        responsible=definition.responsible,
        accountable=definition.accountable,
        waiting_on=waiting_on(task),
        materials=_materials(task, actor),
        shared=_shared(task, actor),
        link_requested=task.link_requested_at is not None,
        needs_session=definition.needs_session,
        session=SessionOut(starts_at=task.session_at, place=task.session_place)
        if task.session_at and task.session_place
        else None,
        confirmed_by=confirmed_by(task),
        reminded_at=None
        if relationship_to(actor, task.assignment) is Relationship.JOINER
        else reminder_sent(task),
        submission=_submission(task, actor),
        documents_needed=definition.documents,
        documents=_documents(task, actor),
        can_add_files=get_settings().can_store_files and can_add_files(actor, task),
        contacts=_contacts(task),
        resource=resource_out(definition.resource) if definition.resource else None,
        feedback=[f for f in feedback if f.task_id == task.id],
        actions=sorted(
            allowed_task_actions(actor, task) - (set() if exceptions else EXCEPTION_ACTIONS)
        ),
    )


def survey_is_open(assignment: OnboardingAssignment, checkpoint_day: int, today: date) -> bool:
    return today >= due_date_for(assignment.joining_date, checkpoint_day)


def joiner_next_tasks(assignment: OnboardingAssignment, today: date) -> list[TaskInstance]:
    """What the joiner can act on now: overdue mandatory, then by due date, started first."""
    ready = [
        t
        for t in assignment.tasks
        if waiting_on(t) == TaskParty.JOINER
        and not session_is_ahead(t)
        and (
            t.definition.survey_checkpoint is None
            or survey_is_open(assignment, t.definition.survey_checkpoint, today)
        )
    ]
    return sorted(
        ready,
        key=lambda t: (
            not (is_overdue(t, today) and t.definition.is_compliance),
            t.due_date,
            t.status != TaskStatus.IN_PROGRESS,
            t.definition.position,
        ),
    )


def _focus(assignment: OnboardingAssignment, today: date) -> FocusOut:
    ready = joiner_next_tasks(assignment, today)
    overdue = [t for t in ready if is_overdue(t, today)]
    if overdue:
        first = overdue[0]
        why = "This training is mandatory and past its due date."
        if not first.definition.is_compliance:
            why = "This is your oldest overdue task."
        more = len(overdue) - 1
        if more:
            why += f" After this, {more} more overdue task{'s' if more > 1 else ''} to clear."
        return FocusOut(title=first.definition.title, message=why, task_id=first.id)
    if ready:
        first = ready[0]
        days = (first.due_date - today).days
        when = "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"
        return FocusOut(
            title=first.definition.title, message=f"This is due {when}.", task_id=first.id
        )
    if any(is_overdue(t, today) for t in assignment.tasks):
        message = "Nothing is needed from you. The overdue items are waiting on other people."
        return FocusOut(title="You have done your part", message=message, task_id=None)
    message = "Nothing is needed from you right now. New steps appear here when they are ready."
    return FocusOut(title="You are all caught up", message=message, task_id=None)


def _pace(tasks: Sequence[TaskInstance], today: date) -> Pace:
    late = [waiting_on(t) for t in tasks if is_overdue(t, today)]
    if TaskParty.JOINER in late:
        return Pace.CATCH_UP
    return Pace.WAITING if late else Pace.ON_PACE


def phase_by_date(day: int) -> Phase:
    """The stage someone should have reached by this day."""
    if day < 1:
        return Phase.PRE_JOINING
    return Phase.ONBOARDING if day <= 30 else Phase.POST_ONBOARDING


def phase_for(tasks: Iterable[TaskInstance], day: int) -> Phase:
    """The stage someone is in. They stay in it until its steps are done, however late it is,
    and never move on before its date."""
    by_date = phase_by_date(day)
    unfinished = {t.definition.phase for t in tasks if t.status != TaskStatus.COMPLETED}
    return next(phase for phase in Phase if phase == by_date or phase in unfinished)


def build_journey(session: Session, actor: Actor, today: date) -> JourneyOut:
    assignment = own_assignment(session, actor)
    ask_for_links(session, [assignment], today)
    tasks = sorted(assignment.tasks, key=lambda t: t.definition.position)
    feedback = shared_feedback(session, assignment)
    day = current_day(assignment.joining_date, today)
    phases = []
    for phase in Phase:
        group = [t for t in tasks if t.definition.phase == phase]
        done = sum(t.status == TaskStatus.COMPLETED for t in group)
        phases.append(PhaseProgressOut(phase=phase, completed=done, total=len(group)))
    visible = [t for t in tasks if can_view_task(actor, t)]
    return JourneyOut(
        full_name=assignment.employee.full_name,
        designation=assignment.employee.designation,
        department=assignment.employee.department.name,
        joining_date=assignment.joining_date,
        manager=person_card(assignment.manager),
        buddy=person_card(assignment.buddy) if assignment.buddy else None,
        current_day=day,
        phase=phase_for(tasks, day),
        completion_percent=completion_percent(tasks),
        expected_percent=expected_percent(tasks, today),
        pace=_pace(tasks, today),
        phases=phases,
        focus=_focus(assignment, today),
        papers=PapersNoticeOut(
            read=assignment.papers_notice_at is not None,
            keep_days=session.scalars(select(CompanySettings.keep_papers_days)).one(),
        ),
        meetings=upcoming(session, assignment, visible, today),
        tasks=[task_out(t, actor, today, feedback) for t in visible],
    )
