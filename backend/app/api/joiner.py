import uuid

from fastapi import APIRouter, status

from app.api.deps import AppSettings, Change, CurrentActor, DbSession, Limit, Offset
from app.schemas.common import Envelope, Saved, ok
from app.schemas.joiner import (
    BuddyThreadOut,
    CallIn,
    HrMessageIn,
    JourneyOut,
    NewItemOut,
    PapersNoticeIn,
    QuestionIn,
    ResourceOut,
    SeenSection,
    SupportOut,
    SurveyIn,
    SurveyOut,
)
from app.services import buddy, news, papers, support, surveys
from app.services.journey import build_journey

router = APIRouter(prefix="/me", tags=["new joiner"])


@router.get("/journey")
def journey(session: DbSession, actor: CurrentActor, settings: AppSettings) -> Envelope[JourneyOut]:
    return ok(build_journey(session, actor, settings.today()))


@router.post("/papers-notice")
def read_papers_notice(body: PapersNoticeIn, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(body, lambda: papers.read_notice(change.session, change.actor, body.keep_days))
    )


@router.get("/new")
def whats_new(session: DbSession, actor: CurrentActor) -> Envelope[list[NewItemOut]]:
    return ok(news.whats_new(session, actor))


@router.post("/seen/{section}", status_code=status.HTTP_204_NO_CONTENT)
def mark_seen(section: SeenSection, session: DbSession, actor: CurrentActor) -> None:
    """Safe to repeat, so it needs no key."""
    news.mark_seen(session, actor, section)
    session.commit()


@router.post("/shared/{item_id}/opened", status_code=status.HTTP_204_NO_CONTENT)
def mark_opened(item_id: uuid.UUID, session: DbSession, actor: CurrentActor) -> None:
    news.mark_opened(session, actor, item_id)
    session.commit()


@router.get("/support")
def get_support(session: DbSession, actor: CurrentActor) -> Envelope[SupportOut]:
    return ok(support.build_support(session, actor))


@router.post("/interventions/{item_id}/acknowledge")
def acknowledge_intervention(item_id: uuid.UUID, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(
            None, lambda: support.acknowledge_intervention(change.session, change.actor, item_id)
        )
    )


@router.post("/hr-notes/{note_id}/acknowledge")
def acknowledge_note(note_id: uuid.UUID, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(None, lambda: support.acknowledge_note(change.session, change.actor, note_id))
    )


@router.post("/hr-messages")
def write_to_hr(body: HrMessageIn, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(body, lambda: support.write_to_hr(change.session, change.actor, body.message))
    )


@router.get("/resources")
def resources(
    session: DbSession, actor: CurrentActor, limit: Limit = 20, offset: Offset = 0
) -> Envelope[list[ResourceOut]]:
    return ok(*support.list_resources(session, actor, limit, offset))


@router.get("/surveys")
def get_surveys(
    session: DbSession, actor: CurrentActor, settings: AppSettings
) -> Envelope[list[SurveyOut]]:
    return ok(surveys.list_surveys(session, actor, settings))


@router.post("/surveys")
def submit_survey(body: SurveyIn, change: Change, settings: AppSettings) -> Envelope[Saved]:
    return ok(
        change.run(
            body, lambda: surveys.submit_survey(change.session, change.actor, body, settings)
        )
    )


@router.get("/buddy")
def buddy_thread(session: DbSession, actor: CurrentActor) -> Envelope[BuddyThreadOut]:
    return ok(buddy.joiner_thread(session, actor))


@router.post("/buddy/questions")
def ask_buddy(body: QuestionIn, change: Change) -> Envelope[Saved]:
    return ok(change.run(body, lambda: buddy.ask(change.session, change.actor, body.question)))


@router.post("/buddy/calls")
def book_call(body: CallIn, change: Change) -> Envelope[Saved]:
    return ok(change.run(body, lambda: buddy.book_call(change.session, change.actor, body.slot_id)))
