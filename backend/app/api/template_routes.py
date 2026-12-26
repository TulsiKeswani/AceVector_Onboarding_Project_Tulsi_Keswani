"""Working on a role's plan. HR and hiring managers use the same routes under their own address;
the services decide which templates and steps each of them may change."""

import uuid

from fastapi import APIRouter

from app.ai.template_ideas import gather_role, suggest
from app.api.assistant import Providers, count_ai_use
from app.api.deps import Change, CurrentActor, DbSession
from app.schemas.common import Envelope, Saved, ok
from app.schemas.hr import (
    IdeasIn,
    IdeasOut,
    SeveralTasksIn,
    TemplateOut,
    TemplateSummaryOut,
    TemplateTaskIn,
)
from app.services import template_drafts, templates

router = APIRouter(prefix="/templates")


@router.get("")
def list_templates(session: DbSession, actor: CurrentActor) -> Envelope[list[TemplateSummaryOut]]:
    return ok(templates.list_templates(session, actor))


@router.get("/{key}")
def get_template(key: str, session: DbSession, actor: CurrentActor) -> Envelope[TemplateOut]:
    return ok(templates.get_template(session, actor, key))


@router.post("/{key}/tasks")
def add_task(key: str, body: TemplateTaskIn, change: Change) -> Envelope[Saved]:
    return ok(change.run(body, lambda: templates.add_task(change.session, change.actor, key, body)))


@router.post("/{key}/tasks/{task_id}")
def edit_task(
    key: str, task_id: uuid.UUID, body: TemplateTaskIn, change: Change
) -> Envelope[Saved]:
    return ok(
        change.run(
            body, lambda: templates.edit_task(change.session, change.actor, key, task_id, body)
        )
    )


@router.delete("/{key}/tasks/{task_id}")
def remove_task(key: str, task_id: uuid.UUID, change: Change) -> Envelope[Saved]:
    return ok(
        change.run(None, lambda: templates.remove_task(change.session, change.actor, key, task_id))
    )


@router.post("/{key}/ideas")
def ideas(
    key: str, body: IdeasIn, session: DbSession, actor: CurrentActor, providers: Providers
) -> Envelope[IdeasOut]:
    """Steps to choose from. Saves nothing."""
    template = templates.editable_template(session, actor, key, lock=False)
    count_ai_use(actor)
    published = template_drafts.published_tasks(session)
    known = gather_role(
        template,
        templates.current_tasks(session, template),
        published,
        template_drafts.company_steps(published),
        body.seen,
    )
    session.close()  # Do not hold a database connection while waiting for the AI.
    return ok(suggest(known, providers))


@router.post("/{key}/ideas/add")
def add_ideas(key: str, body: SeveralTasksIn, change: Change) -> Envelope[Saved]:
    """The ideas a person chose, all together."""
    return ok(
        change.run(
            body, lambda: templates.add_suggested(change.session, change.actor, key, body.tasks)
        )
    )
