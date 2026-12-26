"""Task changes. Every change is locked, permission-checked and audited."""

import uuid
from datetime import UTC, date, datetime
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import Actor, TaskAction, allowed_task_actions, can_view_task
from app.core.errors import ForbiddenError, InvalidRequestError
from app.models import Feedback, TaskInstance
from app.models.enums import TaskStatus
from app.services import audit


def _snapshot(task: TaskInstance) -> dict[str, Any]:
    return {
        "status": task.status.value,
        "due_date": task.due_date.isoformat(),
        "external_link": task.external_link,
        "link_requested": task.link_requested_at is not None,
    }


def _set_status(task: TaskInstance, status: TaskStatus, actor: Actor, now: datetime) -> None:
    done = status == TaskStatus.COMPLETED
    task.status = status
    task.completed_at = now if done else None
    task.completed_by = actor.id if done else None
    if status == TaskStatus.SUBMITTED:
        task.submitted_at = now


def _require_text(value: str | None, what: str, limit: int) -> str:
    cleaned = (value or "").strip()
    if not cleaned or len(cleaned) > limit:
        raise InvalidRequestError(f"{what} is required (up to {limit} characters).")
    return cleaned


def valid_link(value: str | None) -> str:
    cleaned = _require_text(value, "A link", 2048)
    try:
        parts = urlsplit(cleaned)
        valid = parts.scheme in {"http", "https"} and bool(parts.hostname)
    except ValueError:
        valid = False
    if not valid or any(c.isspace() for c in cleaned):
        raise InvalidRequestError("The link must be a valid http or https address.")
    return cleaned


def perform(
    session: Session,
    actor: Actor,
    task_id: uuid.UUID,
    action: TaskAction,
    *,
    text: str | None = None,
    link: str | None = None,
    due_date: date | None = None,
    status: TaskStatus | None = None,
) -> TaskInstance:
    """Apply one action. `text` is the note, the feedback or the reason, by action."""
    # Lock and reload, so the check below uses the latest saved state.
    task = session.scalar(
        select(TaskInstance)
        .where(TaskInstance.id == task_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    # Same answer for "missing" and "not yours", so ids cannot be probed.
    if task is None or not can_view_task(actor, task):
        raise ForbiddenError("This task is not available to you.")
    if action not in allowed_task_actions(actor, task):
        raise ForbiddenError("You cannot do this to the task in its current state.")

    now = datetime.now(UTC)
    before = _snapshot(task)
    reason: str | None = None

    match action:
        case TaskAction.START:
            _set_status(task, TaskStatus.IN_PROGRESS, actor, now)
        case TaskAction.SUBMIT:
            # Whoever approves it needs something to go by.
            task.submission_note = _require_text(text, "What you did", 2000)
            task.submission_link = valid_link(link) if (link or "").strip() else None
            _set_status(task, TaskStatus.SUBMITTED, actor, now)
        case TaskAction.COMPLETE | TaskAction.APPROVE:
            _set_status(task, TaskStatus.COMPLETED, actor, now)
        case TaskAction.REQUEST_CHANGES:
            body = _require_text(text, "Feedback", 2000)
            _set_status(task, TaskStatus.IN_PROGRESS, actor, now)
            task.rework_count += 1
            session.add(
                Feedback(
                    assignment_id=task.assignment_id,
                    task_id=task.id,
                    author_id=actor.id,
                    body=body,
                    shared_with_joiner=True,
                )
            )
        case TaskAction.REQUEST_LINK:
            task.link_requested_at = now
        case TaskAction.ATTACH_LINK:
            task.external_link = valid_link(link)
        case TaskAction.EXTEND:
            reason = _require_text(text, "A reason", 500)
            if due_date is None or due_date <= task.due_date:
                raise InvalidRequestError("The new due date must be later than the current one.")
            task.due_date = due_date
        case TaskAction.OVERRIDE:
            reason = _require_text(text, "A reason", 500)
            if status is None or status in {task.status, TaskStatus.SUBMITTED}:
                raise InvalidRequestError(
                    "Choose a different status: not started, in progress or completed."
                )
            _set_status(task, status, actor, now)
            task.override_reason = reason

    audit.record(
        session,
        actor,
        "task",
        task.id,
        action.value,
        before=before,
        after=_snapshot(task),
        reason=reason,
    )
    session.flush()
    return task
