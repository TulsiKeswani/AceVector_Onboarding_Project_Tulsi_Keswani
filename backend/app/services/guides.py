"""The company's own guides to catalog steps, kept in data/task_guides.json."""

import uuid
from functools import cache
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, joinedload

from app.models import TaskExplanation, TemplateTask
from app.schemas.assistant import GuideSource, TaskGuide
from app.schemas.common import RequestModel
from app.services.catalog import load_catalog, tasks_for

GUIDE_FILE = Path(__file__).resolve().parents[1] / "data" / "task_guides.json"


class GuideBook(RequestModel):
    # By step, for the steps every joiner gets.
    shared: dict[str, TaskGuide]
    # By role, then step.
    roles: dict[str, dict[str, TaskGuide]]


@cache
def _written() -> dict[tuple[str, str, str], TaskGuide]:
    """Found by wording, so a guide never explains a step that HR has since rewritten."""
    book = GuideBook.model_validate_json(GUIDE_FILE.read_text(encoding="utf-8"))
    catalog = load_catalog()
    found = {}
    for template in catalog.templates:
        guides = book.shared | book.roles.get(template.key, {})
        for task in tasks_for(template, catalog.shared_tasks):
            if task.key in guides:
                found[task.key, task.title, task.summary] = guides[task.key]
    return found


def written_guide(definition: TemplateTask) -> TaskGuide | None:
    # Someone who split the step into parts wants it done their way.
    if definition.steps:
        return None
    return _written().get((definition.key, definition.title, definition.summary))


def save_guide(
    session: Session, definition_id: uuid.UUID, guide: TaskGuide, source: GuideSource
) -> None:
    session.execute(
        insert(TaskExplanation)
        .values(
            id=uuid.uuid4(),
            template_task_id=definition_id,
            source=source,
            guide=guide.model_dump(),
        )
        .on_conflict_do_nothing(index_elements=[TaskExplanation.template_task_id])
    )


def sync_guides(session: Session) -> None:
    """Bring saved company guides up to date with the file. Guides from AI are left alone."""
    saved = {e.template_task_id: e for e in session.scalars(select(TaskExplanation))}
    tasks = select(TemplateTask).options(joinedload(TemplateTask.resource))
    for definition in session.scalars(tasks):
        guide = written_guide(definition)
        if guide is None:
            continue
        old = saved.get(definition.id)
        if old is None:
            save_guide(session, definition.id, guide, "company")
        elif old.guide != guide.model_dump():
            old.guide, old.source = guide.model_dump(), "company"
    session.flush()
