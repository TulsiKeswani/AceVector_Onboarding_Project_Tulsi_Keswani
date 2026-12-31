"""Seed the database. Safe to run repeatedly.

python -m app.seed                 templates, resources and the five demo joiners
python -m app.seed --catalog-only  templates and resources only (for production)
"""

import argparse
from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.database import session_factory
from app.core.security import hash_password
from app.core.settings import Settings, get_settings
from app.models import (
    BuddyQuestion,
    BuddySlot,
    Department,
    Feedback,
    OnboardingAssignment,
    PulseSurvey,
    SharedItem,
    TaskInstance,
    User,
)
from app.models.enums import (
    BlockerTag,
    SharedKind,
    SurveyVisibility,
    TaskParty,
    TaskStatus,
    UserRole,
)
from app.services import audit
from app.services.alerts import sync_alert
from app.services.catalog import load_catalog, sync_catalog
from app.services.guides import sync_guides
from app.services.progress import SET_TIME_BEFORE, due_date_for
from app.services.provisioning import NewJoiner, provision
from app.services.risk import assess
from app.services.templates import current_tasks

DEMO_FILE = Path(__file__).resolve().parent / "data" / "demo_people.json"
SEED_LOCK = 90_2026


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PersonSpec(_Strict):
    full_name: str
    email: str
    department: str
    designation: str
    role: UserRole


class SurveySpec(_Strict):
    day: int
    rating: int
    blocker: BlockerTag = BlockerTag.NONE
    comment: str | None = None
    visibility: SurveyVisibility = SurveyVisibility.PRIVATE


class FeedbackSpec(_Strict):
    body: str
    rating: int | None = None
    shared: bool = False


class LinkSpec(_Strict):
    title: str
    url: str


class JoinerSpec(_Strict):
    full_name: str
    email: str
    department: str
    template: str
    manager: str
    buddy: str
    current_day: int = Field(ge=1)
    # Sessions nobody has given a time yet.
    no_time: list[str] = []
    completed: list[str]
    in_progress: list[str] = []
    # Steps waiting for approval, each with what the joiner says they did.
    submitted: dict[str, str] = {}
    links: dict[str, LinkSpec] = {}
    link_requested_days_ago: dict[str, int] = {}
    surveys: list[SurveySpec] = []
    feedback: list[FeedbackSpec] = []
    questions: list[str] = []


class SessionSpec(_Strict):
    """When and where the sample sessions are held."""

    time: time
    place: str


class SlotSpec(_Strict):
    buddy: str
    days_ahead: int = Field(ge=1)
    time: time


class DemoData(_Strict):
    departments: list[str]
    people: list[PersonSpec]
    joiners: list[JoinerSpec]
    sessions: SessionSpec
    buddy_slots: list[SlotSpec] = []


def _set_sessions(
    tasks: Iterable[TaskInstance], spec: JoinerSpec, sessions: SessionSpec, settings: Settings
) -> None:
    """Everything due by now, or in the next few days, was given a time on its due date."""
    zone, soon = ZoneInfo(settings.app_timezone), settings.today() + SET_TIME_BEFORE
    # Someone who has started has been to the session, whatever the time is now.
    been = {*spec.completed, *spec.in_progress, *spec.submitted}
    for task in tasks:
        definition = task.definition
        if (
            definition.needs_session
            and definition.key not in spec.no_time
            and task.due_date <= soon
        ):
            yesterday = settings.today() - timedelta(days=1)
            day = min(task.due_date, yesterday) if definition.key in been else task.due_date
            task.session_at = datetime.combine(day, sessions.time, zone)
            task.session_place = sessions.place


def _finisher(task: TaskInstance, assignment: OnboardingAssignment, hr: User) -> User:
    """The person who would have completed this task."""
    definition = task.definition
    party = definition.accountable if definition.requires_review else definition.responsible
    if party == TaskParty.JOINER:
        return assignment.employee
    if party == TaskParty.MANAGER:
        return assignment.manager
    if party == TaskParty.BUDDY and assignment.buddy is not None:
        return assignment.buddy
    return hr


def _complete(
    task: TaskInstance, assignment: OnboardingAssignment, hr: User, now: datetime
) -> None:
    task.status = TaskStatus.COMPLETED
    task.completed_at = min(datetime.combine(task.due_date, time(12), UTC), now)
    task.completed_by = _finisher(task, assignment, hr).id
    if task.definition.requires_review:
        task.submitted_at = task.completed_at


def _add_missing_steps(
    session: Session, spec: JoinerSpec, employee: User, hr: User, data: DemoData, settings: Settings
) -> None:
    """Sample joiners added before the plan had all its steps get the ones they lack.

    Only for the people in the sample file. The running plan of anyone else never changes.
    """
    assignment = session.scalar(
        select(OnboardingAssignment).where(OnboardingAssignment.employee_id == employee.id)
    )
    if assignment is None or assignment.template.key != spec.template:
        return
    ours = {task.key for task in load_catalog().shared_tasks}
    have = {task.definition.key for task in assignment.tasks}
    added = [
        TaskInstance(definition=step, due_date=due_date_for(assignment.joining_date, step.due_day))
        for step in current_tasks(session, assignment.template)
        if step.key in ours - have
    ]
    if not added:
        return
    _set_sessions(added, spec, data.sessions, settings)
    for task in added:
        if task.definition.key in spec.completed:
            _complete(task, assignment, hr, datetime.now(UTC))
    assignment.tasks.extend(added)
    audit.record(
        session,
        Actor.from_user(hr),
        "assignment",
        assignment.id,
        "sample_steps_added",
        after={"steps": [task.definition.key for task in added]},
    )
    session.flush()


def _share_sample_check_ins(session: Session, spec: JoinerSpec, employee: User) -> None:
    """Sample check-ins sent before they could be shared without a name now are.

    They are invented answers of invented people. A real person's private answer never changes.
    """
    unnamed = {s.day: s for s in spec.surveys if s.visibility == SurveyVisibility.ANONYMOUS}
    sent = session.scalars(
        select(PulseSurvey)
        .join(OnboardingAssignment, OnboardingAssignment.id == PulseSurvey.assignment_id)
        .where(
            OnboardingAssignment.employee_id == employee.id,
            PulseSurvey.visibility == SurveyVisibility.PRIVATE,
        )
    )
    for survey in sent:
        sample = unnamed.get(survey.checkpoint_day)
        if sample and sample.rating == survey.rating:
            survey.visibility, survey.comment = sample.visibility, sample.comment
    session.flush()


def _apply_history(
    session: Session, assignment: OnboardingAssignment, spec: JoinerSpec, hr: User, now: datetime
) -> None:
    tasks = {t.definition.key: t for t in assignment.tasks}

    def noon(day: date) -> datetime:
        return min(datetime.combine(day, time(12), UTC), now)

    for key in spec.completed:
        _complete(tasks[key], assignment, hr, now)
    for key in spec.in_progress:
        tasks[key].status = TaskStatus.IN_PROGRESS
    for key, note in spec.submitted.items():
        tasks[key].status = TaskStatus.SUBMITTED
        tasks[key].submission_note = note
        tasks[key].submitted_at = noon(tasks[key].due_date)
    for key, link in spec.links.items():
        tasks[key].shared.append(
            SharedItem(
                assignment_id=assignment.id,
                shared_by=assignment.manager_id,
                kind=SharedKind.LINK,
                title=link.title,
                url=link.url,
            )
        )
    for key, days in spec.link_requested_days_ago.items():
        tasks[key].link_requested_at = now - timedelta(days=days)

    assignment.surveys = [
        PulseSurvey(
            checkpoint_day=s.day,
            rating=s.rating,
            blocker_tag=s.blocker,
            comment=s.comment,
            visibility=s.visibility,
            created_at=noon(due_date_for(assignment.joining_date, s.day)),
        )
        for s in spec.surveys
    ]
    for item in spec.feedback:
        session.add(
            Feedback(
                assignment_id=assignment.id,
                author_id=assignment.manager_id,
                body=item.body,
                rating=item.rating,
                shared_with_joiner=item.shared,
            )
        )
    for question in spec.questions:
        session.add(
            BuddyQuestion(
                assignment_id=assignment.id, buddy_id=assignment.buddy_id, question=question
            )
        )
    session.flush()


def _seed_slots(
    session: Session, settings: Settings, slots: list[SlotSpec], users: dict[str, User]
) -> None:
    """Offer sample call times, but only to buddies who have never had any."""
    have_slots = set(session.scalars(select(BuddySlot.buddy_id)))
    zone = ZoneInfo(settings.app_timezone)
    for slot in slots:
        buddy = users[slot.buddy]
        if buddy.id not in have_slots:
            day = settings.today() + timedelta(days=slot.days_ahead)
            starts_at = datetime.combine(day, slot.time, zone)
            ends_at = starts_at + timedelta(minutes=30)
            session.add(BuddySlot(buddy_id=buddy.id, starts_at=starts_at, ends_at=ends_at))
    session.flush()


def seed_demo(session: Session, settings: Settings, data: DemoData) -> None:
    departments = {d.name: d for d in session.scalars(select(Department))}
    for name in data.departments:
        if name not in departments:
            departments[name] = Department(name=name)
            session.add(departments[name])
    session.flush()

    users = {u.email: u for u in session.scalars(select(User))}
    for person in data.people:
        if person.email not in users:
            users[person.email] = User(
                **person.model_dump(exclude={"department"}),
                department_id=departments[person.department].id,
            )
            session.add(users[person.email])
    session.flush()

    hr = next(users[p.email] for p in data.people if p.role == UserRole.HR)
    now = datetime.now(UTC)
    for spec in data.joiners:
        if spec.email in users:
            _add_missing_steps(session, spec, users[spec.email], hr, data, settings)
            _share_sample_check_ins(session, spec, users[spec.email])
            continue
        assignment = provision(
            session,
            Actor.from_user(hr),
            NewJoiner(
                full_name=spec.full_name,
                email=spec.email,
                department_id=departments[spec.department].id,
                template_key=spec.template,
                manager_id=users[spec.manager].id,
                buddy_id=users[spec.buddy].id,
                joining_date=settings.today() - timedelta(days=spec.current_day - 1),
            ),
        )
        _set_sessions(assignment.tasks, spec, data.sessions, settings)
        _apply_history(session, assignment, spec, hr, now)
        readiness = assess(assignment.tasks, assignment.surveys, now, settings.app_timezone)
        sync_alert(session, assignment, readiness, now)

    _seed_slots(session, settings, data.buddy_slots, users)

    if settings.demo_password is not None:
        emails = [p.email for p in data.people] + [j.email for j in data.joiners]
        for user in session.scalars(select(User).where(User.email.in_(emails))):
            if user.password_hash is None:
                user.password_hash = hash_password(settings.demo_password.get_secret_value())


def seed(session: Session, settings: Settings, *, catalog_only: bool = False) -> None:
    if not catalog_only and settings.app_env == "production":
        raise SystemExit("Demo data cannot be added in production. Use --catalog-only.")
    # Two seed runs at the same time wait for each other.
    session.execute(select(func.pg_advisory_xact_lock(SEED_LOCK)))
    sync_catalog(session, load_catalog())
    sync_guides(session)
    if not catalog_only:
        data = DemoData.model_validate_json(DEMO_FILE.read_text(encoding="utf-8"))
        seed_demo(session, settings, data)


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the onboarding database.")
    parser.add_argument("--catalog-only", action="store_true")
    args = parser.parse_args()
    with session_factory().begin() as session:
        seed(session, get_settings(), catalog_only=args.catalog_only)
    print("Seed complete.")


if __name__ == "__main__":
    main()
