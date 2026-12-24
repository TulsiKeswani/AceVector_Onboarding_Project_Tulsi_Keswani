from datetime import timedelta

from fastapi import APIRouter, Request, Response
from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.api.deps import SESSION_COOKIE, AppSettings, CurrentUser, DbSession
from app.core.errors import UnauthenticatedError
from app.core.rate_limit import check_rate
from app.core.security import create_token, verify_password
from app.models import OnboardingAssignment, User
from app.models.enums import AssignmentStatus
from app.schemas.auth import LoginIn, MeOut
from app.schemas.common import Envelope, ok

router = APIRouter(prefix="/auth", tags=["auth"])
LOGIN_WINDOW = timedelta(minutes=15)


def _describe(session: Session, user: User) -> MeOut:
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
    )


@router.post("/login")
def login(
    body: LoginIn, request: Request, response: Response, session: DbSession, settings: AppSettings
) -> Envelope[MeOut]:
    address = request.client.host if request.client else "unknown"
    check_rate("login-address", address, 50, LOGIN_WINDOW)
    check_rate("login-email", body.email, 10, LOGIN_WINDOW)

    user = session.scalar(select(User).where(User.email == body.email))
    valid = verify_password(body.password, user.password_hash if user else None)
    if user is None or not valid or not user.is_active:
        raise UnauthenticatedError("That email and password do not match.")

    response.set_cookie(
        SESSION_COOKIE,
        create_token(user.id, settings),
        max_age=settings.session_hours * 3600,
        path="/api",
        httponly=True,
        secure=settings.app_env == "production",
        samesite="lax",
    )
    return ok(_describe(session, user))


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/api")


@router.get("/me")
def me(user: CurrentUser, session: DbSession) -> Envelope[MeOut]:
    return ok(_describe(session, user))
