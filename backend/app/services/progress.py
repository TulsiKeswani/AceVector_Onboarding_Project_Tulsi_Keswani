"""Progress calculations shared by all three dashboards. No database access."""

from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.core.settings import get_settings
from app.models import TaskInstance
from app.models.enums import Phase, TaskParty, TaskStatus

# Added to the plan once, the same for everyone.
COMPANY = "company"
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


def to_give(task: TaskInstance) -> list[dict[str, Any]]:
    """What the plan says a person gives this joiner, and nobody has given yet."""
    asked = [m for m in task.definition.materials if m["given_by"] != COMPANY]
    given = {item.answers for item in task.shared}
    from_manager = [m for m in asked if m["given_by"] == TaskParty.MANAGER.value]
    if None in given and len(from_manager) == 1:
        # The manager shared something without naming it, and only one thing was asked of them.
        given.add(from_manager[0]["title"])
    return [m for m in asked if m["title"] not in given]


def asked_givers(task: TaskInstance) -> list[TaskParty]:
    """Everyone who has been asked for something for this step and has not given it."""
    if task.link_requested_at is None or not _is_open(task):
        return []
    if missing := to_give(task):
        return list(dict.fromkeys(TaskParty(m["given_by"]) for m in missing))
    planned = any(m["given_by"] != COMPANY for m in task.definition.materials)
    # The joiner asked for something the plan did not foresee. That goes to their manager.
    return [] if task.shared or planned else [TaskParty.MANAGER]


def _held_up_by_session(task: TaskInstance) -> bool:
    """No time has been set, or it was set for after the due date and has not come yet."""
    if not _joiner_attends(task) or not _is_open(task):
        return False
    day = session_day(task)
    return day is None or (day > task.due_date and session_is_ahead(task))


def _next_party(task: TaskInstance) -> TaskParty | None:
    if task.status == TaskStatus.COMPLETED:
        return None
    if task.status == TaskStatus.SUBMITTED:
        return task.definition.accountable
    if givers := asked_givers(task):
        return givers[0]
    if _held_up_by_session(task) or to_confirm(task):
        return task.definition.accountable
    return task.definition.responsible


def waiting_on(task: TaskInstance) -> TaskParty | None:
    """Who has to act next. Every message and reminder about a step goes to them.

    It also keeps joiners from being blamed for other people's delays.
    """
    party = _next_party(task)
    if party == TaskParty.BUDDY and task.assignment.buddy_id is None:
        return TaskParty.MANAGER  # They choose the buddy, and stand in until then.
    return party


def reminder_sent(task: TaskInstance) -> datetime | None:
    """When whoever has to act now was reminded. An older one, to someone else, is over."""
    if task.reminded_party is not None and task.reminded_party != waiting_on(task):
        return None
    return task.reminded_at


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
