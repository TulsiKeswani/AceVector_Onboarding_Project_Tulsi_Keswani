import uuid

from fastapi import APIRouter

from app.api.deps import AppSettings, Change
from app.core.access import TaskAction
from app.schemas.common import Envelope, Saved, ok
from app.schemas.joiner import TaskActionIn
from app.services import tasks
from app.services.readiness import refresh_readiness

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("/{task_id}/{action}")
def perform(
    task_id: uuid.UUID,
    action: TaskAction,
    change: Change,
    settings: AppSettings,
    body: TaskActionIn | None = None,
) -> Envelope[Saved]:
    """One endpoint for every role; access.py decides who may do what."""
    details = body or TaskActionIn()

    def apply() -> Saved:
        task = tasks.perform(
            change.session,
            change.actor,
            task_id,
            action,
            text=details.text,
            link=details.link,
            due_date=details.due_date,
            status=details.status,
            session_at=details.session_at,
            place=details.place,
        )
        refresh_readiness(change.session, task.assignment, settings)
        return Saved(id=task.id, status=task.status)

    return ok(change.run(details, apply))
