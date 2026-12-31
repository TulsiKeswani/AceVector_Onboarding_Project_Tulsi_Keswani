"""What HR decides for everyone, such as how long joining papers are kept."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import AppSettings, Change, CurrentActor, DbSession
from app.api.hr import require_hr
from app.core.access import Actor
from app.core.errors import ForbiddenError
from app.schemas.common import Envelope, Saved, ok
from app.schemas.hr import CompanySettingsOut, DailyEmailsIn, KeepPapersIn, KeepPapersTimeIn
from app.services import papers, reminders

router = APIRouter(prefix="/hr", tags=["company settings"], dependencies=[Depends(require_hr)])


def signed_in_with_password(actor: CurrentActor) -> Actor:
    """Anyone may open the sample HR account, and these choices are about real people's files."""
    if not actor.with_password:
        raise ForbiddenError("Sign in with your own password to change this.")
    return actor


KnownHr = Annotated[Actor, Depends(signed_in_with_password)]


@router.get("/settings")
def read(
    session: DbSession, actor: CurrentActor, settings: AppSettings
) -> Envelope[CompanySettingsOut]:
    found = papers.company_settings(session)
    return ok(
        CompanySettingsOut(
            keep_papers_days=found.keep_papers_days,
            stores_files=settings.can_store_files,
            daily_emails=found.daily_emails,
            can_email=settings.brevo_api_key is not None,
            emails_limited=settings.demo_sign_in,
            can_change=actor.with_password,
            leaving=papers.leaving_soon(session, settings),
        )
    )


@router.post("/settings/papers")
def keep_papers_for(body: KeepPapersTimeIn, change: Change, actor: KnownHr) -> Envelope[Saved]:
    return ok(change.run(body, lambda: papers.set_time(change.session, actor, body.days)))


@router.post("/settings/emails")
def turn_daily_emails(body: DailyEmailsIn, change: Change, actor: KnownHr) -> Envelope[Saved]:
    return ok(change.run(body, lambda: reminders.turn(change.session, actor, body.on)))


@router.post("/joiners/{assignment_id}/keep-papers")
def keep_longer(
    assignment_id: uuid.UUID,
    body: KeepPapersIn,
    change: Change,
    actor: KnownHr,
    settings: AppSettings,
) -> Envelope[Saved]:
    return ok(
        change.run(
            body,
            lambda: papers.keep_longer(
                change.session, actor, assignment_id, body, settings.today()
            ),
        )
    )
