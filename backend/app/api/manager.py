import uuid

from fastapi import APIRouter, Depends

from app.ai.manager_assistant import (
    answer_team_question,
    draft_support,
    gather_support,
    gather_team,
)
from app.api import template_routes
from app.api.assistant import Providers, count_ai_use
from app.api.deps import AppSettings, Change, CurrentActor, DbSession, Limit, Offset
from app.core.errors import ForbiddenError
from app.models.enums import UserRole
from app.schemas.assistant import QuestionIn
from app.schemas.common import Envelope, Saved, ok, page
from app.schemas.feedback import FeedbackInsightsOut
from app.schemas.hr import DeclineTemplateIn, ReturnTemplateIn
from app.schemas.manager import (
    ActionItemOut,
    AlertOut,
    BuddyIn,
    BuddyOptionOut,
    FeedbackIn,
    InterventionIn,
    JoinerCardOut,
    JoinerDetailOut,
    ManagerNoteOut,
    OneOnOneIn,
    ResolveIn,
    ReviewIn,
    ReviewsOut,
    SupportDraftOut,
    TeamAnswerOut,
    TeamFiguresOut,
)
from app.services import coaching, feedback, reviews, team, template_drafts
from app.services.readiness import refresh_readiness


def require_manager(actor: CurrentActor) -> None:
    if actor.role != UserRole.MANAGER:
        raise ForbiddenError("This page is for managers.")


router = APIRouter(
    prefix="/manager", tags=["hiring manager"], dependencies=[Depends(require_manager)]
)

# Those who most need attention come first, so the rest are safe to leave out.
MAX_ASKED_ABOUT = 25


@router.get("/joiners")
def joiners(
    session: DbSession,
    actor: CurrentActor,
    settings: AppSettings,
    limit: Limit = 20,
    offset: Offset = 0,
) -> Envelope[list[JoinerCardOut]]:
    team.refresh_alerts(session, team.team(session, actor), settings)
    return ok(*team.list_joiners(session, actor, settings, limit, offset))


@router.get("/overview")
def overview(
    session: DbSession, actor: CurrentActor, settings: AppSettings
) -> Envelope[TeamFiguresOut]:
    return ok(team.figures(session, actor, settings))


@router.get("/feedback-insights")
def feedback_insights(
    session: DbSession, actor: CurrentActor, settings: AppSettings
) -> Envelope[FeedbackInsightsOut]:
    return ok(feedback.for_manager(session, actor, settings))


@router.get("/actions")
def actions(
    session: DbSession,
    actor: CurrentActor,
    settings: AppSettings,
    limit: Limit = 20,
    offset: Offset = 0,
) -> Envelope[list[ActionItemOut]]:
    team.refresh_alerts(session, team.team(session, actor), settings)
    return ok(*page(team.list_actions(session, actor, settings), limit, offset))


@router.get("/joiners/{assignment_id}")
def joiner(
    assignment_id: uuid.UUID, session: DbSession, actor: CurrentActor, settings: AppSettings
) -> Envelope[JoinerDetailOut]:
    return ok(team.joiner_detail(session, actor, assignment_id, settings))


@router.get("/joiners/{assignment_id}/buddy-options")
def buddy_options(
    assignment_id: uuid.UUID,
    session: DbSession,
    actor: CurrentActor,
    limit: Limit = 100,
    offset: Offset = 0,
) -> Envelope[list[BuddyOptionOut]]:
    return ok(*team.buddy_options(session, actor, assignment_id, limit, offset))


@router.post("/joiners/{assignment_id}/buddy")
def assign_buddy(
    assignment_id: uuid.UUID, body: BuddyIn, change: Change, settings: AppSettings
) -> Envelope[Saved]:
    def apply() -> Saved:
        saved = coaching.assign_buddy(change.session, change.actor, assignment_id, body.buddy_id)
        # Buddy tasks stop waiting on the manager, which can change the signals.
        joiner = team.managed_joiner(change.session, change.actor, assignment_id)
        refresh_readiness(change.session, joiner, settings)
        return saved

    return ok(change.run(body, apply))


@router.post("/joiners/{assignment_id}/feedback")
def give_feedback(assignment_id: uuid.UUID, body: FeedbackIn, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(
            body,
            lambda: coaching.give_feedback(change.session, change.actor, assignment_id, body),
        )
    )


@router.post("/joiners/{assignment_id}/support")
def offer_support(
    assignment_id: uuid.UUID, body: InterventionIn, change: Change
) -> Envelope[Saved]:
    return ok(
        change.run(
            body,
            lambda: coaching.offer_support(change.session, change.actor, assignment_id, body),
        )
    )


@router.post("/support/{item_id}/complete")
def finish_support(item_id: uuid.UUID, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(None, lambda: coaching.finish_support(change.session, change.actor, item_id))
    )


@router.post("/support/{item_id}")
def change_one_on_one(item_id: uuid.UUID, body: OneOnOneIn, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(
            body, lambda: coaching.change_one_on_one(change.session, change.actor, item_id, body)
        )
    )


@router.get("/reviews")
def list_reviews(
    session: DbSession, actor: CurrentActor, settings: AppSettings
) -> Envelope[ReviewsOut]:
    """Everyone whose 90 days are over, with the facts of their plan."""
    return ok(reviews.for_manager(session, actor, settings))


@router.post("/joiners/{assignment_id}/review")
def write_review(
    assignment_id: uuid.UUID, body: ReviewIn, change: Change, settings: AppSettings
) -> Envelope[Saved]:
    return ok(
        change.run(
            body,
            lambda: reviews.write(change.session, change.actor, assignment_id, body, settings),
        )
    )


@router.get("/alerts")
def alerts(
    session: DbSession,
    actor: CurrentActor,
    settings: AppSettings,
    limit: Limit = 20,
    offset: Offset = 0,
) -> Envelope[list[AlertOut]]:
    team.refresh_alerts(session, team.team(session, actor), settings)
    return ok(*team.list_alerts(session, actor, limit, offset))


@router.post("/alerts/{alert_id}/resolve")
def resolve_alert(alert_id: uuid.UUID, body: ResolveIn, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(
            body,
            lambda: coaching.resolve_alert(change.session, change.actor, alert_id, body.note),
        )
    )


@router.get("/notes")
def notes(
    session: DbSession, actor: CurrentActor, limit: Limit = 20, offset: Offset = 0
) -> Envelope[list[ManagerNoteOut]]:
    return ok(*team.list_notes(session, actor, limit, offset))


@router.post("/notes/{note_id}/read")
def read_note(note_id: uuid.UUID, change: Change) -> Envelope[Saved]:
    return ok(change.run(None, lambda: coaching.read_note(change.session, change.actor, note_id)))


router.include_router(template_routes.router)


@router.post("/templates/{key}/send-back")
def send_template_back(key: str, body: ReturnTemplateIn, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(
            body,
            lambda: template_drafts.send_back(change.session, change.actor, key, body.note),
        )
    )


@router.post("/templates/{key}/decline")
def decline_template(key: str, body: DeclineTemplateIn, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(
            body, lambda: template_drafts.decline(change.session, change.actor, key, body.note)
        )
    )


@router.post("/ask")
def ask(
    body: QuestionIn,
    session: DbSession,
    actor: CurrentActor,
    settings: AppSettings,
    providers: Providers,
) -> Envelope[TeamAnswerOut]:
    count_ai_use(actor)
    assignments = team.team(session, actor)
    cards, _ = team.list_joiners(session, actor, settings, limit=MAX_ASKED_ABOUT, offset=0)
    known = gather_team(assignments, cards, settings.today())
    session.close()  # Do not hold a database connection while waiting for the AI.
    return ok(answer_team_question(body.question, known, providers))


@router.post("/joiners/{assignment_id}/suggest-support")
def suggest_support(
    assignment_id: uuid.UUID,
    session: DbSession,
    actor: CurrentActor,
    settings: AppSettings,
    providers: Providers,
) -> Envelope[SupportDraftOut]:
    """Drafts a message for the manager to edit and send. Saves nothing."""
    assignment = team.managed_joiner(session, actor, assignment_id)
    count_ai_use(actor)
    card = team.joiner_card(assignment, None, settings)
    known = gather_support(assignment, card, settings.today())
    session.close()
    return ok(draft_support(known, providers))
