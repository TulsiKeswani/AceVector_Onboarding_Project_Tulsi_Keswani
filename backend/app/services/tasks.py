"""Task changes. Every change is locked, permission-checked and audited."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import Actor, TaskAction, allowed_task_actions, can_give, can_view_task
from app.core.errors import ConflictError, ForbiddenError, InvalidRequestError
from app.core.settings import get_settings
from app.models import Feedback, TaskInstance
from app.models.enums import TaskStatus
from app.services import audit, shared
from app.services.progress import is_overdue, reminder_sent, to_give, waiting_on

FURTHEST_SESSION = timedelta(days=180)


def _snapshot(task: TaskInstance) -> dict[str, Any]:
    return {
        "status": task.status.value,
        "due_date": task.due_date.isoformat(),
        "link_requested": task.link_requested_at is not None,
        "session_at": task.session_at.isoformat() if task.session_at else None,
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


def name_for(address: str) -> str:
    """Shown when a link was given without a name."""
    return f"Link on {urlsplit(address).hostname}"[:200]


def _papers_are_in(task: TaskInstance) -> bool:
    """Whether documents were asked for and sent. Refuses when some are missing.

    Without file storage nobody can upload, so a note on how they were sent is asked for instead.
    """
    needed = task.definition.documents
    if not needed or not get_settings().can_store_files:
        return False
    sent = {d.name for d in task.documents if d.deleted_at is None}
    missing = [name for name in needed if name not in sent]
    if missing:
        raise InvalidRequestError(f"Please upload these first: {', '.join(missing)}.")
    return True


def _gave_everything(actor: Actor, task: TaskInstance) -> None:
    """A step whose point is to give the joiner something is not done until they have it."""
    left = [m["title"] for m in to_give(task) if can_give(actor, task, m["title"])]
    if left:
        raise InvalidRequestError(f"Please give them this first: {', '.join(left)}.")


def _place(value: str | None) -> str:
    """A room in words, or a safe link to join."""
    place = _require_text(value, "The place or link", 500)
    return valid_link(place) if "://" in place else place


def _remind(task: TaskInstance, now: datetime) -> None:
    """Once a day at most, and only about something late."""
    zone = ZoneInfo(get_settings().app_timezone)
    today = now.astimezone(zone).date()
    if not is_overdue(task, today):
        raise InvalidRequestError("This is not late yet, so there is nothing to remind about.")
    last = reminder_sent(task)
    if last is not None and last.astimezone(zone).date() == today:
        raise ConflictError("A reminder was already sent today.")
    task.reminded_at, task.reminded_party = now, waiting_on(task)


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
    session_at: datetime | None = None,
    place: str | None = None,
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
            # Whoever approves it needs something to go by: the papers asked for, or a note.
            if _papers_are_in(task) and not (text or "").strip():
                task.submission_note = None
            else:
                task.submission_note = _require_text(text, "What you did", 2000)
            task.submission_link = valid_link(link) if (link or "").strip() else None
            _set_status(task, TaskStatus.SUBMITTED, actor, now)
        case TaskAction.COMPLETE | TaskAction.APPROVE:
            if action == TaskAction.COMPLETE:
                _gave_everything(actor, task)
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
            address = valid_link(link)
            shared.add_link(session, actor, task.assignment, task, name_for(address), address)
        case TaskAction.SET_SESSION:
            if session_at is None or not now < session_at <= now + FURTHEST_SESSION:
                raise InvalidRequestError("Choose a time in the future, within 6 months.")
            task.session_place = _place(place)
            task.session_at = session_at
            # Setting the time is the answer to any reminder.
            task.reminded_at = task.reminded_party = None
        case TaskAction.MISSED_SESSION:
            # They need a new time, and until then nobody can say that they are late.
            task.missed_sessions += 1
            task.session_at = task.session_place = None
            task.reminded_at = task.reminded_party = None
        case TaskAction.REMIND:
            _remind(task, now)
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
