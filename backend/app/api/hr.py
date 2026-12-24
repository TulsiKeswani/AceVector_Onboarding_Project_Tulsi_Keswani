import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.ai.hr_assistant import HrFacts, answer_hr_question, gather, write_summary
from app.api.assistant import Providers, count_ai_use
from app.api.deps import AppSettings, Change, CurrentActor, DbSession, Limit, Offset
from app.core.errors import ForbiddenError
from app.models import OnboardingAssignment
from app.models.enums import Phase, ReadinessBand, TaskParty, UserRole
from app.schemas.assistant import QuestionIn
from app.schemas.common import Envelope, Saved, ok, page
from app.schemas.hr import (
    HrAnswerOut,
    HrJoinerDetailOut,
    HrJoinerOut,
    HrNoteSentOut,
    HrSummaryOut,
    InviteOut,
    NewJoinerIn,
    NoteIn,
    OptionsOut,
    OverviewOut,
    SuggestedNoteOut,
    WorkItemOut,
)
from app.services import organisation, people_ops, samples
from app.services.team import refresh_alerts


def require_hr(actor: CurrentActor) -> None:
    if actor.role != UserRole.HR:
        raise ForbiddenError("This page is for the HR team.")


router = APIRouter(prefix="/hr", tags=["hr"], dependencies=[Depends(require_hr)])


def _joiners(
    session: DbSession, actor: CurrentActor, settings: AppSettings
) -> list[OnboardingAssignment]:
    """Every active joiner, with their alerts brought up to date."""
    found = organisation.everyone(session, actor)
    if refresh_alerts(session, found, settings):
        found = organisation.everyone(session, actor)
    return list(found)


Joiners = Annotated[list[OnboardingAssignment], Depends(_joiners)]


@router.get("/overview")
def overview(session: DbSession, joiners: Joiners, settings: AppSettings) -> Envelope[OverviewOut]:
    return ok(organisation.overview(session, joiners, settings))


@router.get("/joiners")
def joiners(
    session: DbSession,
    joiners: Joiners,
    settings: AppSettings,
    search: Annotated[str | None, Query(max_length=100)] = None,
    department: Annotated[str | None, Query(max_length=100)] = None,
    phase: Phase | None = None,
    band: ReadinessBand | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> Envelope[list[HrJoinerOut]]:
    rows = organisation.joiner_rows(session, joiners, settings)
    chosen = organisation.filter_rows(rows, search, department, phase, band)
    return ok(*page(chosen, limit, offset))


@router.post("/joiners")
def add_joiner(body: NewJoinerIn, change: Change, settings: AppSettings) -> Envelope[Saved]:
    today = settings.today()
    return ok(
        change.run(body, lambda: people_ops.add_joiner(change.session, change.actor, body, today))
    )


@router.get("/joiners/{assignment_id}")
def joiner(
    assignment_id: uuid.UUID, session: DbSession, actor: CurrentActor, settings: AppSettings
) -> Envelope[HrJoinerDetailOut]:
    assignment = organisation.one_joiner(session, actor, assignment_id)
    return ok(organisation.joiner_detail(session, actor, assignment, settings))


@router.post("/joiners/{assignment_id}/invite")
def invite(
    assignment_id: uuid.UUID, session: DbSession, actor: CurrentActor
) -> Envelope[InviteOut]:
    """Makes a sign-up link. Safe to repeat: a new link replaces the last one.

    It has no Idempotency-Key, because the stored reply would then contain the secret link.
    """
    return ok(people_ops.create_invite(session, actor, assignment_id))


@router.get("/work")
def work(
    joiners: Joiners,
    settings: AppSettings,
    due: Literal["overdue", "soon"] | None = None,
    owner: TaskParty | None = None,
    department: Annotated[str | None, Query(max_length=100)] = None,
    for_hr: bool | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> Envelope[list[WorkItemOut]]:
    items = [
        i
        for i in organisation.work_items(joiners, settings.today())
        if (due is None or i.is_overdue == (due == "overdue"))
        and owner in (None, i.owner)
        and department in (None, i.department)
        and for_hr in (None, i.for_hr)
    ]
    return ok(*page(items, limit, offset))


@router.get("/suggested-notes")
def suggested_notes(
    session: DbSession,
    joiners: Joiners,
    settings: AppSettings,
    limit: Limit = 20,
    offset: Offset = 0,
) -> Envelope[list[SuggestedNoteOut]]:
    found = organisation.suggested_notes(session, joiners, settings.today())
    return ok(*page(found, limit, offset))


@router.get("/notes")
def notes(
    session: DbSession, limit: Limit = 20, offset: Offset = 0
) -> Envelope[list[HrNoteSentOut]]:
    return ok(*organisation.list_notes(session, limit, offset))


@router.post("/notes")
def send_note(body: NoteIn, change: Change) -> Envelope[Saved]:
    return ok(change.run(body, lambda: people_ops.send_note(change.session, change.actor, body)))


@router.get("/options")
def options(session: DbSession, settings: AppSettings) -> Envelope[OptionsOut]:
    choices = organisation.options(session)
    if settings.demo_sign_in:
        choices.sample = samples.sample_joiner(choices)
    return ok(choices)


def _ai_facts(
    session: DbSession, actor: CurrentActor, joiners: Joiners, settings: AppSettings
) -> HrFacts:
    count_ai_use(actor)
    known = gather(
        organisation.overview(session, joiners, settings),
        organisation.joiner_rows(session, joiners, settings),
        joiners,
        settings.today(),
    )
    session.close()  # Do not hold a database connection while waiting for the AI.
    return known


AiFacts = Annotated[HrFacts, Depends(_ai_facts)]


@router.post("/ask")
def ask(body: QuestionIn, known: AiFacts, providers: Providers) -> Envelope[HrAnswerOut]:
    return ok(answer_hr_question(body.question, known, providers))


@router.post("/summary")
def summary(known: AiFacts, providers: Providers) -> Envelope[HrSummaryOut]:
    return ok(write_summary(known, providers))
