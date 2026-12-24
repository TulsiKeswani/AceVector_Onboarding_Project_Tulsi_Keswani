"""Changes HR makes. Each one is audited."""

import hashlib
import secrets
import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import ConflictError, InvalidRequestError
from app.core.security import hash_password
from app.models import HrManagerNote, User
from app.models.enums import UserRole
from app.schemas.common import Saved
from app.schemas.hr import InviteOut, NewJoinerIn, NoteIn
from app.services import audit
from app.services.organisation import one_joiner
from app.services.provisioning import NewJoiner, provision

# Nobody starts out late because HR added them close to their joining date.
CATCH_UP = timedelta(days=2)
INVITE_LIFETIME = timedelta(days=7)
EARLIEST_START, LATEST_START = timedelta(days=30), timedelta(days=365)


def add_joiner(session: Session, actor: Actor, body: NewJoinerIn, today: date) -> Saved:
    if not today - EARLIEST_START <= body.joining_date <= today + LATEST_START:
        raise InvalidRequestError("Choose a joining date from the last 30 days or the next year.")
    assignment = provision(
        session, actor, NewJoiner(**body.model_dump(), earliest_due=today + CATCH_UP)
    )
    return Saved(id=assignment.id, status="added")


def send_note(session: Session, actor: Actor, body: NoteIn) -> Saved:
    if body.assignment_id is not None:
        assignment = one_joiner(session, actor, body.assignment_id)
        if assignment.manager_id != body.manager_id:
            raise InvalidRequestError("This joiner now has a different manager. Please refresh.")
    elif body.shared_with_joiner:
        raise InvalidRequestError("Choose a joiner before sharing the note with them.")
    manager = session.get(User, body.manager_id)
    if manager is None or not manager.is_active or manager.role != UserRole.MANAGER:
        raise InvalidRequestError("Choose an active manager.")
    note = HrManagerNote(author_id=actor.id, **body.model_dump())
    session.add(note)
    session.flush()
    after = {"manager_id": str(manager.id), "shared_with_joiner": body.shared_with_joiner}
    audit.record(session, actor, "hr_note", note.id, "send", after=after)
    return Saved(id=note.id, status="sent")


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_invite(session: Session, actor: Actor, assignment_id: uuid.UUID) -> InviteOut:
    """A new link replaces the previous one, so a link sent to the wrong person can be stopped."""
    assignment = one_joiner(session, actor, assignment_id)
    employee = assignment.employee
    if employee.password_hash is not None:
        raise ConflictError("This person has already set up their account.")
    token, expires_at = secrets.token_urlsafe(32), datetime.now(UTC) + INVITE_LIFETIME
    employee.invite_hash, employee.invite_expires_at = _digest(token), expires_at
    audit.record(session, actor, "assignment", assignment.id, "invite")
    session.commit()
    return InviteOut(token=token, expires_at=expires_at)


def accept_invite(session: Session, token: str, password: str) -> User:
    """Sets the first password. The link then stops working."""
    user = session.scalar(select(User).where(User.invite_hash == _digest(token)).with_for_update())
    if (
        user is None
        or not user.is_active
        or user.password_hash is not None
        or user.invite_expires_at is None
        or user.invite_expires_at < datetime.now(UTC)
    ):
        raise InvalidRequestError("This link no longer works. Ask HR for a new one.")
    user.password_hash = hash_password(password)
    user.invite_hash = user.invite_expires_at = None
    audit.record(session, Actor.from_user(user), "user", user.id, "set_password")
    session.commit()
    return user
