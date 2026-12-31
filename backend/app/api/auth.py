from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Cookie, Request, Response
from sqlalchemy import delete, exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.deps import SESSION_COOKIE, AppSettings, CurrentSignIn, CurrentUser, DbSession
from app.core.errors import NotFoundError, UnauthenticatedError
from app.core.rate_limit import check_rate
from app.core.security import create_token, read_token, verify_password
from app.core.settings import Settings
from app.models import EndedSession, OnboardingAssignment, User
from app.models.enums import AssignmentStatus, UserRole
from app.schemas.auth import AcceptInviteIn, LoginIn, MeOut, SampleIn, SampleOut
from app.schemas.common import Envelope, ok
from app.services import invites, samples

router = APIRouter(prefix="/auth", tags=["auth"])
LOGIN_WINDOW = timedelta(minutes=15)
# A service in front of the API can pass on many people, so it may do much more than one person.
PER_SERVICE, MOST_SERVICES = 600, 4


def _describe(session: Session, user: User, settings: Settings, *, with_password: bool) -> MeOut:
    own = exists().where(OnboardingAssignment.employee_id == user.id)
    buddy = exists().where(
        OnboardingAssignment.buddy_id == user.id,
        OnboardingAssignment.status == AssignmentStatus.ACTIVE,
    )
    has_onboarding, is_buddy = session.execute(select(own, buddy)).one()
    return MeOut(
        id=user.id,
        full_name=user.full_name,
        role=user.role,
        designation=user.designation,
        has_onboarding=has_onboarding,
        is_buddy=is_buddy,
        demo_controls=settings.demo_controls and user.role == UserRole.HR,
        is_sample=not with_password,
    )


def _address(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _check_address(request: Request, scope: str, limit: int) -> None:
    """Limits one visitor by address.

    A visitor can put a made-up address in front of the list that each service adds to. So the
    addresses that the services saw themselves, at the end of it, are limited too.
    """
    check_rate(scope, _address(request), limit, LOGIN_WINDOW)
    passed_on = request.headers.get("x-forwarded-for", "").split(",")[1:]
    for address in {a.strip() for a in passed_on[-MOST_SERVICES:]} - {""}:
        check_rate(f"{scope}-service", address, PER_SERVICE, LOGIN_WINDOW)


def _start_session(
    response: Response, user: User, settings: Settings, *, with_password: bool
) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        create_token(user.id, settings, with_password=with_password),
        max_age=settings.session_hours * 3600,
        path="/api",
        httponly=True,
        secure=settings.app_env == "production",
        samesite="lax",
    )


@router.post("/login")
def login(
    body: LoginIn, request: Request, response: Response, session: DbSession, settings: AppSettings
) -> Envelope[MeOut]:
    _check_address(request, "login-address", 50)
    check_rate("login-email", body.email, 10, LOGIN_WINDOW)

    user = session.scalar(select(User).where(User.email == body.email))
    valid = verify_password(body.password, user.password_hash if user else None)
    if user is None or not valid or not user.is_active:
        raise UnauthenticatedError("That email and password do not match.")

    _start_session(response, user, settings, with_password=True)
    return ok(_describe(session, user, settings, with_password=True))


@router.post("/accept-invite")
def accept_invite(
    body: AcceptInviteIn,
    request: Request,
    response: Response,
    session: DbSession,
    settings: AppSettings,
) -> Envelope[MeOut]:
    """A new joiner sets their first password and is signed in."""
    _check_address(request, "invite-address", 20)
    user = invites.accept(session, body.token, body.password)
    _start_session(response, user, settings, with_password=True)
    return ok(_describe(session, user, settings, with_password=True))


@router.get("/samples")
def list_samples(session: DbSession, settings: AppSettings) -> Envelope[list[SampleOut]]:
    """Sample accounts to look around with. Empty unless DEMO_SIGN_IN is on."""
    return ok(samples.list_samples(session) if settings.demo_sign_in else [])


@router.post("/sample")
def sample_sign_in(
    body: SampleIn, request: Request, response: Response, session: DbSession, settings: AppSettings
) -> Envelope[MeOut]:
    """Signs in as a sample person without a password."""
    if not settings.demo_sign_in:
        raise NotFoundError("Sample accounts are off.")
    _check_address(request, "sample-address", 50)
    user = samples.sample_user(session, body.key)
    _start_session(response, user, settings, with_password=False)
    return ok(_describe(session, user, settings, with_password=False))


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    session: DbSession,
    settings: AppSettings,
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> None:
    """Ends this sign-in on the server too, so a copy of the cookie stops working as well."""
    response.delete_cookie(SESSION_COOKIE, path="/api")
    if token is None:
        return
    try:
        sign_in = read_token(token, settings)
    except UnauthenticatedError:
        return  # It had already run out.
    ended = insert(EndedSession).values(id=sign_in.session_id, expires_at=sign_in.expires_at)
    session.execute(ended.on_conflict_do_nothing())
    session.execute(delete(EndedSession).where(EndedSession.expires_at < func.now()))
    session.commit()


@router.get("/me")
def me(
    user: CurrentUser, sign_in: CurrentSignIn, session: DbSession, settings: AppSettings
) -> Envelope[MeOut]:
    return ok(_describe(session, user, settings, with_password=sign_in.with_password))
