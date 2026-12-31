"""Says once a day, by email, what is waiting on each person. HR turns it on or off."""

import uuid
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.settings import Settings
from app.email.client import EmailResult, Mailer
from app.email.reminder import reminder_email
from app.models import DailyEmail, JourneyReview, OnboardingAssignment, TaskInstance, User
from app.models.enums import AssignmentStatus, TaskParty, TaskStatus, UserRole
from app.schemas.common import Saved
from app.services import audit
from app.services.journey import assignment_details
from app.services.papers import SETTINGS_ID, company_settings
from app.services.progress import session_is_ahead, waiting_on
from app.services.team import review_is_open

SATURDAY = 5
# Long enough to know that someone already had theirs.
FORGET_AFTER = timedelta(days=30)


def turn(session: Session, actor: Actor, on: bool) -> Saved:
    rule = company_settings(session, lock=True)
    if rule.daily_emails != on:
        audit.record(
            session,
            actor,
            "company_settings",
            SETTINGS_ID,
            "edit",
            before={"daily_emails": rule.daily_emails},
            after={"daily_emails": on},
        )
        rule.daily_emails = on
    return Saved(id=SETTINGS_ID, status="on" if on else "off")


def _is_waiting(task: TaskInstance, today: date) -> bool:
    if task.status == TaskStatus.COMPLETED or session_is_ahead(task):
        return False
    return task.due_date <= today or task.status == TaskStatus.SUBMITTED


def waiting_now(session: Session, today: date) -> dict[User, list[str]]:
    """What each person has to do now, oldest first. Only step names and first names."""
    joiners = session.scalars(
        select(OnboardingAssignment)
        .where(OnboardingAssignment.status == AssignmentStatus.ACTIVE)
        .options(*assignment_details())
    ).all()
    # People who have not signed up yet get the welcome email instead.
    can_sign_in = (User.is_active, User.password_hash.is_not(None))
    hr = session.scalars(select(User).where(User.role == UserRole.HR, *can_sign_in)).all()
    written = set(session.scalars(select(JourneyReview.assignment_id)))
    found: dict[User, list[tuple[date, str]]] = defaultdict(list)
    for assignment in joiners:
        joiner = assignment.employee
        about = joiner.full_name.split()[0]
        for task in assignment.tasks:
            party, title = waiting_on(task), task.definition.title
            if party is None or not _is_waiting(task, today):
                continue
            if party == TaskParty.JOINER:
                found[joiner].append((task.due_date, title))
            elif party == TaskParty.MANAGER:
                found[assignment.manager].append((task.due_date, f"{title}, for {about}"))
            elif party == TaskParty.BUDDY and assignment.buddy is not None:
                found[assignment.buddy].append((task.due_date, f"{title}, for {about}"))
            else:  # HR also looks after IT's work, as IT does not sign in.
                for person in hr:
                    if person is not joiner:
                        found[person].append((task.due_date, f"{title}, for {about}"))
        if review_is_open(assignment, today) and assignment.id not in written:
            found[assignment.manager].append((today, f"90-day review, for {about}"))
    return {
        person: [text for _, text in sorted(items)]
        for person, items in found.items()
        if person.is_active and person.password_hash is not None
    }


def _claim(session: Session, user_id: uuid.UUID, today: date) -> bool:
    """Only one run can take someone's email of the day, even with two servers."""
    mine = session.scalar(
        insert(DailyEmail)
        .values(user_id=user_id, day=today)
        .on_conflict_do_nothing()
        .returning(DailyEmail.user_id)
    )
    session.commit()
    return mine is not None


def send_all(session: Session, mailer: Mailer, settings: Settings) -> int:
    today = settings.today()
    if (
        settings.brevo_api_key is None
        or today.weekday() >= SATURDAY
        or not company_settings(session).daily_emails
    ):
        return 0
    session.execute(delete(DailyEmail).where(DailyEmail.day < today - FORGET_AFTER))
    emails = [
        (
            person.id,
            reminder_email(
                name=person.full_name,
                address=person.email,
                waiting=waiting,
                website=settings.website_url,
            ),
        )
        for person, waiting in waiting_now(session, today).items()
        # Nobody has signed in here, so the strict rule for addresses applies.
        if settings.may_email(person.email, with_password=False)
    ]
    session.commit()
    sent = 0
    for user_id, email in emails:
        if not _claim(session, user_id, today):
            continue
        result = mailer.send(email, with_password=False)
        sent += result == EmailResult.SENT
        if result in {EmailResult.BUSY, EmailResult.UNAVAILABLE}:
            # It was surely not sent. Give it back, and leave the rest for the next try.
            session.execute(
                delete(DailyEmail).where(DailyEmail.user_id == user_id, DailyEmail.day == today)
            )
            session.commit()
            raise ConnectionError("The email service is not answering.")
    return sent
