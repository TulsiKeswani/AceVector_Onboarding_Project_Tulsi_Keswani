from datetime import timedelta
from typing import Annotated
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Header, Query, Request

from app.api.deps import AppSettings, Change, CurrentActor, DbSession
from app.api.hr import EMAILS_PER_HOUR, require_hr
from app.api.sharing import read_body
from app.core.rate_limit import check_rate
from app.schemas.common import Envelope, Saved, ok
from app.schemas.sheets import (
    AddPeopleIn,
    CheckedSheetOut,
    CheckSheetIn,
    SheetOut,
    WaitingInvitesOut,
)
from app.services import candidate_sheets
from app.services.sheets import read_sheet

HOUR = timedelta(hours=1)
READS_PER_HOUR, CHECKS_PER_HOUR, ADDS_PER_HOUR = 60, 300, 20

router = APIRouter(
    prefix="/hr/candidate-sheets", tags=["candidate sheets"], dependencies=[Depends(require_hr)]
)


async def sheet_body(request: Request, actor: CurrentActor) -> bytes:
    """Only HR's file is taken in at all."""
    require_hr(actor)
    return await read_body(request)


@router.post("/read")
def read(
    actor: CurrentActor,
    content: Annotated[bytes, Depends(sheet_body)],
    x_file_name: Annotated[str, Header(min_length=1, max_length=1000)],
    sheet: Annotated[str | None, Query(max_length=100)] = None,
) -> Envelope[SheetOut]:
    """Sends back what the file holds. Nothing in it is kept, also not about rejected people."""
    check_rate("sheet-read", str(actor.id), READS_PER_HOUR, HOUR)
    return ok(read_sheet(unquote(x_file_name), content, sheet))


@router.post("/check")
def check(body: CheckSheetIn, session: DbSession, actor: CurrentActor) -> Envelope[CheckedSheetOut]:
    check_rate("sheet-check", str(actor.id), CHECKS_PER_HOUR, HOUR)
    return ok(candidate_sheets.check(session, actor, body))


@router.post("/add")
def add(body: AddPeopleIn, change: Change, settings: AppSettings) -> Envelope[Saved]:
    session, actor = change.session, change.actor
    check_rate("sheet-add", str(actor.id), ADDS_PER_HOUR, HOUR)
    return ok(
        change.run(body, lambda: candidate_sheets.add(session, actor, body, settings.today()))
    )


@router.get("/waiting-emails")
def waiting_emails(session: DbSession) -> Envelope[WaitingInvitesOut]:
    return ok(
        WaitingInvitesOut(
            people=candidate_sheets.waiting_invites(session), emails_per_hour=EMAILS_PER_HOUR
        )
    )
