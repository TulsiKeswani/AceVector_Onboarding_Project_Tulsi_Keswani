import uuid
from collections.abc import Iterator
from datetime import timedelta
from typing import Annotated

import httpx
from fastapi import APIRouter, Cookie, Depends
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert

from app.ai.client import Provider, configured_providers
from app.ai.joiner_assistant import answer_question, gather
from app.ai.task_explainer import TaskFacts, explain
from app.api.deps import AppSettings, CurrentActor, DbSession
from app.core.access import Actor, can_view_task
from app.core.errors import ForbiddenError
from app.core.rate_limit import check_rate
from app.models import Resource, TaskExplanation, TaskInstance
from app.schemas.assistant import AnswerOut, ExplanationOut, QuestionIn
from app.schemas.common import Envelope, ok
from app.services.journey import own_assignment

router = APIRouter(prefix="/assistant", tags=["assistant"])

HOURLY_LIMIT = 30
AI_OFF_COOKIE = "acevector_ai_off"


def count_ai_use(actor: Actor) -> None:
    check_rate("assistant", str(actor.id), HOURLY_LIMIT, timedelta(hours=1))


def ai_switched_off(
    settings: AppSettings, value: Annotated[str | None, Cookie(alias=AI_OFF_COOKIE)] = None
) -> bool:
    """The demo controls can pretend AI is down. Ignored unless DEMO_CONTROLS is on."""
    return settings.demo_controls and value is not None


AiOff = Annotated[bool, Depends(ai_switched_off)]


def get_providers(settings: AppSettings, ai_off: AiOff) -> Iterator[list[Provider]]:
    if ai_off:
        yield []
        return
    with httpx.Client(timeout=settings.ai_timeout_seconds) as http:
        yield configured_providers(settings, http)


Providers = Annotated[list[Provider], Depends(get_providers)]


@router.post("/ask")
def ask(
    body: QuestionIn,
    session: DbSession,
    actor: CurrentActor,
    settings: AppSettings,
    providers: Providers,
) -> Envelope[AnswerOut]:
    count_ai_use(actor)
    assignment = own_assignment(session, actor)
    resources = session.scalars(
        select(Resource)
        .where(or_(Resource.template_id.is_(None), Resource.template_id == assignment.template_id))
        .order_by(Resource.title)
    )
    known = gather(assignment, resources, settings.today())
    session.close()  # Do not hold a database connection while waiting for the AI.
    return ok(answer_question(body.question, known, providers))


@router.post("/tasks/{task_id}/explain")
def explain_task(
    task_id: uuid.UUID, session: DbSession, actor: CurrentActor, providers: Providers
) -> Envelope[ExplanationOut]:
    task = session.get(TaskInstance, task_id)
    if task is None or not can_view_task(actor, task):
        raise ForbiddenError("This task is not available to you.")

    definition_id = task.template_task_id
    saved = session.scalar(
        select(TaskExplanation).where(TaskExplanation.template_task_id == definition_id)
    )
    if saved is not None:
        return ok(ExplanationOut.model_validate(saved, from_attributes=True))

    count_ai_use(actor)
    facts = TaskFacts.from_definition(task.definition)
    session.close()
    steps, source = explain(facts, providers)
    degraded = source == "fallback"
    if not degraded:
        session.execute(
            insert(TaskExplanation)
            .values(id=uuid.uuid4(), template_task_id=definition_id, source=source, steps=steps)
            .on_conflict_do_nothing(index_elements=[TaskExplanation.template_task_id])
        )
        session.commit()
    return ok(ExplanationOut(steps=steps, source=source, degraded=degraded))
