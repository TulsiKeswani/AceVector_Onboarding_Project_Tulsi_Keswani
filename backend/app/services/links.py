"""Asks for what the plan says someone gives the joiner, before the step is due.

The plan names each thing and who gives it, so nobody has to remember or decide again.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import OnboardingAssignment, TaskInstance
from app.models.enums import TaskStatus
from app.services import audit
from app.services.progress import to_give

ASK_BEFORE = timedelta(days=3)
REASON = f"Asked automatically, {ASK_BEFORE.days} days before the step is due"
_NOT_DONE = (TaskStatus.NOT_STARTED, TaskStatus.IN_PROGRESS)


def _is_time_to_ask(task: TaskInstance, today: date) -> bool:
    return (
        task.status in _NOT_DONE
        and task.link_requested_at is None
        and task.due_date <= today + ASK_BEFORE
        and bool(to_give(task))
    )


def ask_for_links(session: Session, joiners: Sequence[OnboardingAssignment], today: date) -> bool:
    """Safe to repeat: each step is asked for once. Says whether it asked for any."""
    due: list[uuid.UUID] = [t.id for a in joiners for t in a.tasks if _is_time_to_ask(t, today)]
    if not due:
        return False
    # Two people may look at once. The lock and second check stop a request being made twice.
    waiting = session.scalars(
        select(TaskInstance)
        .where(TaskInstance.id.in_(due))
        .order_by(TaskInstance.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    asked = [t for t in waiting if _is_time_to_ask(t, today)]
    for task in asked:
        task.link_requested_at = datetime.now(UTC)
        audit.record(
            session,
            None,
            "task",
            task.id,
            "request_link",
            before={"link_requested": False},
            after={"link_requested": True},
            reason=REASON,
        )
    session.commit()
    return bool(asked)
