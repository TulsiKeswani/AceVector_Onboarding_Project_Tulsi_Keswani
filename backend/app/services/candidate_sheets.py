"""Checks the chosen people of a sheet, then adds all of them or nobody."""

import re
import uuid
from collections import Counter
from datetime import UTC, date, datetime

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import ForbiddenError, InvalidRequestError
from app.models import Department, OnboardingAssignment, RaciTemplate, User
from app.models.enums import AssignmentStatus, InviteStatus, TemplateStatus, UserRole
from app.schemas.common import Saved
from app.schemas.sheets import (
    MAX_ADDED,
    AddPeopleIn,
    CheckedPersonOut,
    CheckedSheetOut,
    CheckSheetIn,
    SheetPersonIn,
    WaitingInviteOut,
)
from app.services import audit
from app.services.matching import best_match
from app.services.people_ops import CATCH_UP, check_joining_date
from app.services.provisioning import REMOVED_EARLIER, NewJoiner, provision_all
from app.services.sheets import clean

# Sample accounts are open to everyone, so they can only add a few at a time.
MAX_ADDED_BY_SAMPLE = 20
# Stricter than one address typed by hand, because a cell can hold anything.
_ADDRESS = re.compile(r"[^@\s,;:<>()\"]+@[^@\s,;:<>()\"]+\.[^@\s.,;:<>()\"]{2,}")


def most_at_once(actor: Actor) -> int:
    return MAX_ADDED if actor.with_password else MAX_ADDED_BY_SAMPLE


def _problem(name: str, email: str) -> str | None:
    if not name:
        return "The name is missing."
    if len(name) > 120 or len(name) < 2 or not any(c.isalpha() for c in name):
        return "This does not look like a name."
    if not email:
        return "The email is missing."
    if len(email) > 254 or not _ADDRESS.fullmatch(email):
        return "This email is not right."
    return None


def check(session: Session, actor: Actor, body: CheckSheetIn) -> CheckedSheetOut:
    """Suggests a plan and a manager for each person. Saves nothing."""
    templates = session.execute(
        select(RaciTemplate.key, RaciTemplate.designation)
        .where(RaciTemplate.status == TemplateStatus.PUBLISHED, RaciTemplate.tasks.any())
        .order_by(RaciTemplate.designation)
    ).all()
    departments = session.scalars(select(Department).order_by(Department.name)).all()
    managers = session.scalars(
        select(User)
        .where(User.role == UserRole.MANAGER, User.is_active)
        .order_by(User.full_name, User.id)
    ).all()
    busy: Counter[uuid.UUID] = Counter(
        dict(
            session.execute(
                select(OnboardingAssignment.manager_id, func.count())
                .where(OnboardingAssignment.status == AssignmentStatus.ACTIVE)
                .group_by(OnboardingAssignment.manager_id)
            )
            .tuples()
            .all()
        )
    )
    emails = {clean(p.email).lower() for p in body.people}
    known = {
        email: is_active
        for email, is_active in session.execute(
            select(User.email, User.is_active).where(User.email.in_(emails))
        )
    }
    roles, places = [t.designation for t in templates], [d.name for d in departments]

    def one(person: SheetPersonIn) -> CheckedPersonOut:
        name, email = clean(person.full_name), clean(person.email).lower()
        already = known.get(email) is True
        template, template_match = best_match(person.role, roles)
        place, department_match = best_match(person.department, places, shortened=True)
        department_id = None if place is None else departments[place].id
        # The least busy manager of the department, counting the people above in this list.
        team = [m.id for m in managers if m.department_id == department_id]
        manager_id = min(team, key=lambda m: busy[m]) if team else None
        if manager_id is not None and not already:
            busy[manager_id] += 1
        return CheckedPersonOut(
            row=person.row,
            full_name=name,
            email=email,
            role=person.role,
            department=person.department,
            already_added=already,
            problem=None
            if already
            else REMOVED_EARLIER
            if email in known
            else _problem(name, email),
            template_key=None if template is None else templates[template].key,
            template_match=template_match,
            department_id=department_id,
            department_match=department_match,
            manager_id=manager_id,
        )

    return CheckedSheetOut(people=[one(p) for p in body.people], most_at_once=most_at_once(actor))


def add(session: Session, actor: Actor, body: AddPeopleIn, today: date) -> Saved:
    """Everything is checked again here, because the page may be out of date."""
    if len(body.people) > most_at_once(actor):
        raise ForbiddenError(
            f"The sample account can add up to {MAX_ADDED_BY_SAMPLE} people at a time."
        )
    emails = Counter(p.email for p in body.people)
    twice = next((email for email, count in emails.items() if count > 1), None)
    if twice:
        raise InvalidRequestError(f"Nobody was added. {twice} is in the list twice.")
    for person in body.people:
        wrong = _problem(person.full_name, person.email)
        if wrong:
            raise InvalidRequestError(f"Nobody was added. {person.full_name}: {wrong}")
        check_joining_date(person.joining_date, today)

    # A joiner works in their manager's department.
    chosen = {p.manager_id for p in body.people}
    department = {
        user_id: department_id
        for user_id, department_id in session.execute(
            select(User.id, User.department_id).where(User.id.in_(chosen))
        )
    }
    if chosen - department.keys():
        raise InvalidRequestError("Nobody was added. Choose an active manager for everyone.")
    joiners = [
        NewJoiner(
            **p.model_dump(),
            department_id=department[p.manager_id],
            earliest_due=today + CATCH_UP,
        )
        for p in body.people
    ]
    added = provision_all(session, actor, joiners)
    import_id = uuid.uuid4()
    audit.record(
        session, actor, "candidate_sheet", import_id, "import", after={"people": len(added)}
    )
    return Saved(id=import_id, status="added")


def waiting_invites(session: Session) -> list[WaitingInviteOut]:
    """Joiners who cannot sign in yet and whose welcome email was not sent."""
    link_given_by_hand = and_(
        User.invite_status == InviteStatus.NOT_SENT,
        User.invite_hash.is_not(None),
        User.invite_expires_at > datetime.now(UTC),
    )
    query = (
        select(OnboardingAssignment.id, User.full_name, User.email, User.invite_status)
        .join(User, OnboardingAssignment.employee_id == User.id)
        .where(
            OnboardingAssignment.status == AssignmentStatus.ACTIVE,
            User.is_active,
            User.password_hash.is_(None),
            or_(
                User.invite_status == InviteStatus.NOT_SENT,
                User.invite_status == InviteStatus.FAILED,
            ),
            # An email would stop a link that HR already sent themselves.
            ~link_given_by_hand,
        )
        .order_by(OnboardingAssignment.joining_date, User.full_name)
    )
    return [
        WaitingInviteOut(
            assignment_id=row.id,
            full_name=row.full_name,
            email=row.email,
            failed=row.invite_status == InviteStatus.FAILED,
        )
        for row in session.execute(query)
    ]
