"""Demo controls for a live walkthrough. Off unless DEMO_CONTROLS is set."""

import uuid

from fastapi import APIRouter, Depends, Response

from app.api.assistant import AI_OFF_COOKIE, AiOff
from app.api.deps import AppSettings, Change, CurrentActor, DbSession
from app.api.hr import require_hr
from app.core.errors import NotFoundError
from app.schemas.common import Envelope, Saved, ok
from app.schemas.hr import AiSwitchIn, DemoOut
from app.services import demo, organisation


def require_demo(settings: AppSettings) -> None:
    if not settings.demo_controls:
        raise NotFoundError("Demo controls are off.")


router = APIRouter(
    prefix="/hr/demo", tags=["demo"], dependencies=[Depends(require_hr), Depends(require_demo)]
)


@router.get("")
def controls(
    session: DbSession, actor: CurrentActor, settings: AppSettings, ai_off: AiOff
) -> Envelope[DemoOut]:
    joiners = organisation.everyone(session, actor)
    return ok(demo.choices(joiners, settings.today(), ai_off=ai_off))


@router.post("/ai", status_code=204)
def switch_ai(body: AiSwitchIn, response: Response, settings: AppSettings) -> None:
    """Affects this browser only, for every role that signs in with it."""
    if body.off:
        response.set_cookie(
            AI_OFF_COOKIE,
            "1",
            max_age=3600,
            path="/api",
            httponly=True,
            secure=settings.app_env == "production",
            samesite="lax",
        )
    else:
        response.delete_cookie(AI_OFF_COOKIE, path="/api")


@router.post("/{assignment_id}/missed-training")
def missed_training(
    assignment_id: uuid.UUID, change: Change, settings: AppSettings
) -> Envelope[Saved]:
    return ok(
        change.run(
            None, lambda: demo.miss_training(change.session, change.actor, assignment_id, settings)
        )
    )


@router.post("/{assignment_id}/low-day-30")
def low_day_30(assignment_id: uuid.UUID, change: Change, settings: AppSettings) -> Envelope[Saved]:
    return ok(
        change.run(
            None, lambda: demo.low_day_30(change.session, change.actor, assignment_id, settings)
        )
    )
