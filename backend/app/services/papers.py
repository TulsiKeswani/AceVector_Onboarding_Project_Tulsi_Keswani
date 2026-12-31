"""How long joining papers are kept. HR sets the time, and the files then go by themselves.

Only the file goes. The record that it was received and checked stays.
"""

import logging
import uuid
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.access import Actor, Relationship, relationship_to
from app.core.errors import ForbiddenError, InvalidRequestError, NotFoundError
from app.core.settings import Settings
from app.models import CompanySettings, JoinerDocument, OnboardingAssignment, TaskInstance
from app.models.enums import AssignmentStatus, TaskStatus
from app.schemas.common import Saved
from app.schemas.hr import KeepPapersIn, PapersLeavingOut
from app.services import audit
from app.services.journey import own_assignment
from app.storage.client import Storage

logger = logging.getLogger("app.papers")

# HR always sees what will go this long before, also right after the time is changed.
WARNING = timedelta(days=7)
LONGEST = timedelta(days=365)
ONBOARDING_DAYS = 90
SETTINGS_ID = uuid.UUID(int=1)


def company_settings(session: Session, *, lock: bool = False) -> CompanySettings:
    query = select(CompanySettings)
    return session.scalars(query.with_for_update() if lock else query).one()


def read_notice(session: Session, actor: Actor, days: int) -> Saved:
    """The joiner says that they read it. The number of days is what they were shown."""
    assignment = own_assignment(session, actor)
    if company_settings(session).keep_papers_days != days:
        raise InvalidRequestError("This has just changed. Please read it again.")
    if assignment.papers_notice_at is None:
        assignment.papers_notice_at = datetime.now(UTC)
        audit.record(
            session,
            actor,
            "assignment",
            assignment.id,
            "papers_notice",
            after={"keep_papers_days": days},
        )
    return Saved(id=assignment.id, status="read")


def _deleted_on(assignment: OnboardingAssignment, rule: CompanySettings, zone: ZoneInfo) -> date:
    if assignment.removed_at is not None:
        ended = assignment.removed_at.astimezone(zone).date()
    else:
        ended = assignment.joining_date + timedelta(days=ONBOARDING_DAYS)
    day = max(
        ended + timedelta(days=rule.keep_papers_days),
        rule.papers_changed_at.astimezone(zone).date() + WARNING,
    )
    return max(day, assignment.keep_papers_until or day)


def _leaving(session: Session, settings: Settings, by: date) -> list[tuple[JoinerDocument, date]]:
    """Papers whose file goes on or before this day. Nothing goes before HR has checked it."""
    rule, zone = company_settings(session), ZoneInfo(settings.app_timezone)
    last_joining = by - timedelta(days=ONBOARDING_DAYS + rule.keep_papers_days)
    papers = session.scalars(
        select(JoinerDocument)
        .join(TaskInstance, TaskInstance.id == JoinerDocument.task_id)
        .join(OnboardingAssignment, OnboardingAssignment.id == TaskInstance.assignment_id)
        .where(
            JoinerDocument.name.is_not(None),
            JoinerDocument.deleted_at.is_(None),
            or_(
                OnboardingAssignment.status == AssignmentStatus.REMOVED,
                (TaskInstance.status == TaskStatus.COMPLETED)
                & (OnboardingAssignment.joining_date <= last_joining),
            ),
        )
        .options(
            joinedload(JoinerDocument.task)
            .joinedload(TaskInstance.assignment)
            .joinedload(OnboardingAssignment.employee)
        )
    )
    dated = [(paper, _deleted_on(paper.task.assignment, rule, zone)) for paper in papers]
    return [(paper, day) for paper, day in dated if day <= by]


def leaving_soon(session: Session, settings: Settings) -> list[PapersLeavingOut]:
    """One row for each person, soonest first."""
    found = _leaving(session, settings, settings.today() + WARNING)
    people = {paper.task.assignment: day for paper, day in found}
    papers = Counter(paper.task.assignment for paper, _ in found)
    rows = [
        PapersLeavingOut(
            assignment_id=assignment.id,
            full_name=assignment.employee.full_name,
            papers=papers[assignment],
            # A day that has passed goes with the next daily run.
            deletes_on=max(day, settings.today()),
            removed=assignment.status == AssignmentStatus.REMOVED,
        )
        for assignment, day in people.items()
    ]
    return sorted(rows, key=lambda r: (r.deletes_on, r.full_name))


def set_time(session: Session, actor: Actor, days: int) -> Saved:
    rule = company_settings(session, lock=True)
    if rule.keep_papers_days != days:
        before = {"keep_papers_days": rule.keep_papers_days}
        rule.keep_papers_days, rule.papers_changed_at = days, datetime.now(UTC)
        audit.record(
            session,
            actor,
            "company_settings",
            SETTINGS_ID,
            "edit",
            before=before,
            after={"keep_papers_days": days},
        )
    return Saved(id=SETTINGS_ID, status="saved")


def keep_longer(
    session: Session, actor: Actor, assignment_id: uuid.UUID, body: KeepPapersIn, today: date
) -> Saved:
    assignment = session.scalar(
        select(OnboardingAssignment)
        .where(OnboardingAssignment.id == assignment_id)
        .with_for_update()
    )
    if assignment is None:
        raise NotFoundError("This person was not found.")
    if relationship_to(actor, assignment) is Relationship.JOINER:
        raise ForbiddenError("Someone else in HR has to decide about your own papers.")
    if not today < body.until <= today + LONGEST:
        raise InvalidRequestError("Choose a day in the next 12 months.")
    before = assignment.keep_papers_until
    assignment.keep_papers_until = body.until
    audit.record(
        session,
        actor,
        "assignment",
        assignment.id,
        "keep_papers",
        before={"until": before.isoformat() if before else None},
        after={"until": body.until.isoformat()},
        reason=body.reason,
    )
    return Saved(id=assignment.id, status="kept")


def delete_due(session: Session, storage: Storage, settings: Settings) -> int:
    """Each file on its own, so one that cannot be deleted now does not stop the rest."""
    if not storage.ready:
        return 0
    due = [paper.id for paper, _ in _leaving(session, settings, settings.today())]
    session.rollback()
    done = 0
    for paper_id in due:
        paper = session.scalar(
            select(JoinerDocument)
            .where(JoinerDocument.id == paper_id, JoinerDocument.deleted_at.is_(None))
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if paper is None:
            continue
        assignment = session.scalars(
            select(OnboardingAssignment)
            .where(OnboardingAssignment.id == paper.task.assignment_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).one()
        rule, zone = company_settings(session), ZoneInfo(settings.app_timezone)
        # HR may have kept it longer a moment ago.
        if _deleted_on(assignment, rule, zone) > settings.today():
            session.rollback()
            continue
        if not storage.delete(paper.storage_key):
            logger.warning("A paper could not be deleted yet. It is tried again tomorrow.")
            session.rollback()
            continue
        paper.deleted_at, paper.file_name = datetime.now(UTC), "Deleted file"
        audit.record(
            session, None, "task", paper.task_id, "paper_deleted", after={"item": str(paper.id)}
        )
        session.commit()
        done += 1
    return done
