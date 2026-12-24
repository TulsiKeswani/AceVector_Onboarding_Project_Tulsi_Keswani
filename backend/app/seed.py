"""Seed the database. Safe to run repeatedly.

python -m app.seed                 templates, resources and the five demo joiners
python -m app.seed --catalog-only  templates and resources only (for production)
"""

import argparse
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.database import session_factory
from app.core.security import hash_password
from app.core.settings import Settings, get_settings
from app.models import (
    Department,
    Feedback,
    OnboardingAssignment,
    PulseSurvey,
    TaskInstance,
    User,
)
from app.models.enums import BlockerTag, TaskParty, TaskStatus, UserRole
from app.services.alerts import sync_alert
from app.services.catalog import load_catalog, sync_catalog
from app.services.progress import due_date_for
from app.services.provisioning import NewJoiner, provision
from app.services.risk import assess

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


class FeedbackSpec(_Strict):
    body: str
    rating: int | None = None
    shared: bool = False


class JoinerSpec(_Strict):
    full_name: str
    email: str
    department: str
    template: str
    manager: str
    buddy: str
    current_day: int = Field(ge=1)
    completed: list[str]
    in_progress: list[str] = []
    submitted: list[str] = []
    links: dict[str, str] = {}
    link_requested_days_ago: dict[str, int] = {}
    surveys: list[SurveySpec] = []
    feedback: list[FeedbackSpec] = []


class DemoData(_Strict):
    departments: list[str]
    people: list[PersonSpec]
    joiners: list[JoinerSpec]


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


def _apply_history(
    session: Session, assignment: OnboardingAssignment, spec: JoinerSpec, hr: User, now: datetime
) -> None:
    tasks = {t.definition.key: t for t in assignment.tasks}

    def noon(day: date) -> datetime:
        return min(datetime.combine(day, time(12), UTC), now)

    for key in spec.completed:
        task = tasks[key]
        task.status = TaskStatus.COMPLETED
        task.completed_at = noon(task.due_date)
        task.completed_by = _finisher(task, assignment, hr).id
        if task.definition.requires_review:
            task.submitted_at = task.completed_at
    for key in spec.in_progress:
        tasks[key].status = TaskStatus.IN_PROGRESS
    for key in spec.submitted:
        tasks[key].status = TaskStatus.SUBMITTED
        tasks[key].submitted_at = noon(tasks[key].due_date)
    for key, link in spec.links.items():
        tasks[key].external_link = link
    for key, days in spec.link_requested_days_ago.items():
        tasks[key].link_requested_at = now - timedelta(days=days)

    assignment.surveys = [
        PulseSurvey(
            checkpoint_day=s.day,
            rating=s.rating,
            blocker_tag=s.blocker,
            comment=s.comment,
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
        _apply_history(session, assignment, spec, hr, now)
        readiness = assess(assignment.tasks, assignment.surveys, now, settings.app_timezone)
        sync_alert(session, assignment, readiness, now)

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
