from datetime import timedelta

from fastapi import APIRouter, Request, Response
from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.api.deps import SESSION_COOKIE, AppSettings, CurrentSignIn, CurrentUser, DbSession
from app.core.errors import NotFoundError, UnauthenticatedError
from app.core.rate_limit import check_rate
from app.core.security import create_token, verify_password
from app.core.settings import Settings
from app.models import OnboardingAssignment, User
from app.models.enums import AssignmentStatus, UserRole
from app.schemas.auth import AcceptInviteIn, LoginIn, MeOut, SampleIn, SampleOut
from app.schemas.common import Envelope, ok
from app.services import invites, samples

router = APIRouter(prefix="/auth", tags=["auth"])
LOGIN_WINDOW = timedelta(minutes=15)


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
    check_rate("login-address", _address(request), 50, LOGIN_WINDOW)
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
    check_rate("invite-address", _address(request), 20, LOGIN_WINDOW)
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
    check_rate("sample-address", _address(request), 50, LOGIN_WINDOW)
    user = samples.sample_user(session, body.key)
    _start_session(response, user, settings, with_password=False)
    return ok(_describe(session, user, settings, with_password=False))


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/api")


@router.get("/me")
def me(
    user: CurrentUser, sign_in: CurrentSignIn, session: DbSession, settings: AppSettings
) -> Envelope[MeOut]:
    return ok(_describe(session, user, settings, with_password=sign_in.with_password))
