"""Progress calculations shared by all three dashboards. No database access."""

from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.settings import get_settings
from app.models import TaskInstance
from app.models.enums import Phase, TaskParty, TaskStatus

# How long before a session is due that someone is asked to set its time.
SET_TIME_BEFORE = timedelta(days=3)


def due_date_for(joining_date: date, due_day: int) -> date:
    """Day 1 is the joining date; day -1 is the day before. There is no day 0."""
    return joining_date + timedelta(days=due_day - 1 if due_day > 0 else due_day)


def current_day(joining_date: date, today: date) -> int:
    """Day of the journey, using the same numbering. Negative before joining."""
    offset = (today - joining_date).days
    return offset + 1 if offset >= 0 else offset


def is_overdue(task: TaskInstance, today: date) -> bool:
    return task.status != TaskStatus.COMPLETED and task.due_date < today


def session_day(task: TaskInstance) -> date | None:
    if task.session_at is None:
        return None
    return task.session_at.astimezone(ZoneInfo(get_settings().app_timezone)).date()


def _is_open(task: TaskInstance) -> bool:
    return task.status in {TaskStatus.NOT_STARTED, TaskStatus.IN_PROGRESS}


def _joiner_attends(task: TaskInstance) -> bool:
    return task.definition.needs_session and task.definition.responsible == TaskParty.JOINER


def confirmed_by(task: TaskInstance) -> TaskParty | None:
    """Who says that a session took place. A joiner cannot tick off a meeting alone.

    A step with a review is not included, as the reviewer already checks it.
    """
    if not _joiner_attends(task) or task.definition.requires_review:
        return None
    return task.definition.accountable


def session_was_held(task: TaskInstance) -> bool:
    return task.session_at is not None and task.session_at <= datetime.now(UTC)


def awaits_session(task: TaskInstance) -> bool:
    """The joiner has nothing to do on this step until its session has been held."""
    return _joiner_attends(task) and not session_was_held(task)


def to_confirm(task: TaskInstance) -> bool:
    """The session's time has passed, and whoever held it has not said how it went."""
    return _is_open(task) and confirmed_by(task) is not None and session_was_held(task)


def session_is_ahead(task: TaskInstance) -> bool:
    """The time is set and has not come yet, so there is nothing to chase."""
    return _is_open(task) and task.session_at is not None and task.session_at > datetime.now(UTC)


def needs_time(task: TaskInstance, today: date) -> bool:
    """A session is near or late, and nobody has said when it is."""
    return (
        task.definition.needs_session
        and (
            task.status == TaskStatus.NOT_STARTED
            or (task.status == TaskStatus.IN_PROGRESS and _joiner_attends(task))
        )
        and task.session_at is None
        and task.due_date <= today + SET_TIME_BEFORE
    )


def _held_up_by_session(task: TaskInstance) -> bool:
    """No time has been set, or it was set for after the due date and has not come yet."""
    if not _joiner_attends(task) or not _is_open(task):
        return False
    day = session_day(task)
    return day is None or (day > task.due_date and session_is_ahead(task))


def waiting_on(task: TaskInstance) -> TaskParty | None:
    """Who has to act next. Keeps joiners from being blamed for other people's delays."""
    if task.status == TaskStatus.COMPLETED:
        return None
    if task.status == TaskStatus.SUBMITTED:
        return task.definition.accountable
    if task.link_requested_at is not None and not task.shared:
        return TaskParty.MANAGER
    if task.definition.responsible == TaskParty.BUDDY and task.assignment.buddy_id is None:
        return TaskParty.MANAGER
    if _held_up_by_session(task) or to_confirm(task):
        return task.definition.accountable
    return task.definition.responsible


def _percent(part: int, whole: int) -> int:
    return round(100 * part / whole) if whole else 0


def completion_percent(tasks: Sequence[TaskInstance]) -> int:
    return _percent(sum(t.status == TaskStatus.COMPLETED for t in tasks), len(tasks))


def expected_percent(tasks: Sequence[TaskInstance], today: date) -> int:
    """Share of the plan that should be finished by now."""
    return _percent(sum(t.due_date < today for t in tasks), len(tasks))


def phase_completion(tasks: Sequence[TaskInstance]) -> dict[Phase, int]:
    return {
        phase: completion_percent([t for t in tasks if t.definition.phase == phase])
        for phase in Phase
    }
