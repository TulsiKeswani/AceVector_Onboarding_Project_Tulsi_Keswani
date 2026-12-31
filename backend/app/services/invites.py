"""Private sign-up links: made, emailed, replaced and used.

A link holds a random secret that works once. Only its hash is stored, so nobody can read a
working link from the database, and a new link always stops the one before it.
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import ConflictError, ForbiddenError, InvalidRequestError
from app.core.security import hash_password
from app.core.settings import Settings
from app.email.client import Email, EmailResult, Mailer
from app.email.welcome import new_password_email, welcome_email
from app.models import OnboardingAssignment, User
from app.models.enums import InviteStatus
from app.schemas.hr import InviteEmailOut, InviteOut
from app.services import audit
from app.services.organisation import one_joiner

INVITE_LIFETIME = timedelta(hours=48)

_EXPLAIN = {
    EmailResult.SENT: "The email is on its way.",
    EmailResult.NOT_SET_UP: "Email is not set up yet. Create a link and send it yourself.",
    EmailResult.NOT_ALLOWED: "The sample account only emails approved addresses. "
    "Sign in with a password, or create a link and send it yourself.",
    EmailResult.TIMED_OUT: "The email service took too long, so we cannot be sure it was sent. "
    "Ask the joiner, or send it again.",
    EmailResult.BUSY: "The email service is at its limit. Try again later.",
    EmailResult.REFUSED: "The email service refused this email. Check the address and the sender.",
    EmailResult.UNAVAILABLE: "The email service is not available. Try again in a few minutes.",
}


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _new_link(
    session: Session, actor: Actor, assignment_id: uuid.UUID, *, may_reset: bool = False
) -> tuple[OnboardingAssignment, str, datetime]:
    assignment = one_joiner(session, actor, assignment_id)
    # Two requests at once wait here, so only one link can be valid.
    employee = assignment.employee
    session.execute(select(User.id).where(User.id == employee.id).with_for_update())
    session.refresh(employee)
    if employee.password_hash is not None:
        if not may_reset:
            # A link in HR's hands would open an account that holds private answers.
            raise ConflictError(
                "This person has already set up their account. A new link can only be emailed."
            )
        _check_reset(actor)
    token, expires_at = secrets.token_urlsafe(32), datetime.now(UTC) + INVITE_LIFETIME
    employee.invite_hash, employee.invite_expires_at = _digest(token), expires_at
    employee.invite_sent_at = None
    return assignment, token, expires_at


def _check_reset(actor: Actor) -> None:
    if not actor.with_password:
        raise ForbiddenError(
            "The sample account cannot send a new password link. Sign in with a password."
        )


def create_link(session: Session, actor: Actor, assignment_id: uuid.UUID) -> InviteOut:
    """For HR to send by hand. It replaces any link that was emailed before."""
    assignment, token, expires_at = _new_link(session, actor, assignment_id)
    assignment.employee.invite_status = InviteStatus.NOT_SENT
    audit.record(session, actor, "assignment", assignment.id, "invite")
    session.commit()
    return InviteOut(token=token, expires_at=expires_at)


def email_link(
    session: Session, actor: Actor, assignment_id: uuid.UUID, mailer: Mailer, settings: Settings
) -> InviteEmailOut:
    """Email a new link. If that fails the joiner and their plan stay, and HR can try again.

    Someone who already has a password gets a link to choose another. The old one works until then.
    """
    if settings.brevo_api_key is None:
        assignment = one_joiner(session, actor, assignment_id)
        if assignment.employee.password_hash is not None:
            _check_reset(actor)
            raise ConflictError("Email is not set up yet, so a new link cannot be sent.")
        return _finish(session, actor, assignment, EmailResult.NOT_SET_UP)

    assignment, token, expires_at = _new_link(session, actor, assignment_id, may_reset=True)
    message = _message(assignment, token, expires_at, settings)
    # Failed until proven otherwise, so a crash while sending never looks like a success.
    assignment.employee.invite_status = InviteStatus.FAILED
    # Saves the link and frees the database connection before waiting for the email service.
    session.commit()
    result = mailer.send(message, with_password=actor.with_password)
    return _finish(session, actor, assignment, result)


def _finish(
    session: Session, actor: Actor, assignment: OnboardingAssignment, result: EmailResult
) -> InviteEmailOut:
    sent = result == EmailResult.SENT
    employee = assignment.employee
    employee.invite_status = InviteStatus.SENT if sent else InviteStatus.FAILED
    employee.invite_sent_at = datetime.now(UTC) if sent else None
    kind = "CANDIDATE_INVITE" if employee.password_hash is None else "PASSWORD_LINK"
    audit.record(
        session,
        actor,
        "assignment",
        assignment.id,
        f"{kind}_{'SENT' if sent else 'FAILED'}",
        after=None if sent else {"result": result.value},
    )
    session.commit()
    return InviteEmailOut(status=employee.invite_status, message=_EXPLAIN[result])


def _message(
    assignment: OnboardingAssignment, token: str, expires_at: datetime, settings: Settings
) -> Email:
    employee = assignment.employee
    until = expires_at.astimezone(ZoneInfo(settings.app_timezone))
    # Browsers never send the part after "#" to a server, so it stays out of every log.
    if employee.password_hash is not None:
        return new_password_email(
            name=employee.full_name,
            address=employee.email,
            link=f"{settings.website_url}/welcome?reset#{token}",
            expires_at=until,
        )
    return welcome_email(
        name=employee.full_name,
        address=employee.email,
        role=employee.designation,
        department=employee.department.name,
        joining_date=assignment.joining_date,
        manager=assignment.manager.full_name,
        buddy=assignment.buddy.full_name if assignment.buddy else None,
        website=settings.website_url,
        link=f"{settings.website_url}/welcome#{token}",
        expires_at=until,
    )


def accept(session: Session, token: str, password: str) -> User:
    """Sets the password. The link and any earlier sign-in then stop working."""
    user = session.scalar(select(User).where(User.invite_hash == _digest(token)).with_for_update())
    if (
        user is None
        or not user.is_active
        or user.invite_expires_at is None
        or user.invite_expires_at < datetime.now(UTC)
    ):
        raise InvalidRequestError("This link no longer works. Ask HR for a new one.")
    user.password_hash, user.password_set_at = hash_password(password), datetime.now(UTC)
    user.invite_hash = user.invite_expires_at = None
    audit.record(session, Actor.from_user(user), "user", user.id, "set_password")
    session.commit()
    return user
