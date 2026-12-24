"""Progress calculations shared by all three dashboards. No database access."""

from collections.abc import Sequence
from datetime import date, timedelta

from app.models import TaskInstance
from app.models.enums import Phase, TaskParty, TaskStatus


def due_date_for(joining_date: date, due_day: int) -> date:
    """Day 1 is the joining date; day -1 is the day before. There is no day 0."""
    return joining_date + timedelta(days=due_day - 1 if due_day > 0 else due_day)


def current_day(joining_date: date, today: date) -> int:
    """Day of the journey, using the same numbering. Negative before joining."""
    offset = (today - joining_date).days
    return offset + 1 if offset >= 0 else offset


def is_overdue(task: TaskInstance, today: date) -> bool:
    return task.status != TaskStatus.COMPLETED and task.due_date < today


def waiting_on(task: TaskInstance) -> TaskParty | None:
    """Who has to act next. Keeps joiners from being blamed for other people's delays."""
    if task.status == TaskStatus.COMPLETED:
        return None
    if task.status == TaskStatus.SUBMITTED:
        return task.definition.accountable
    if task.link_requested_at is not None and task.external_link is None:
        return TaskParty.MANAGER
    if task.definition.responsible == TaskParty.BUDDY and task.assignment.buddy_id is None:
        return TaskParty.MANAGER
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
