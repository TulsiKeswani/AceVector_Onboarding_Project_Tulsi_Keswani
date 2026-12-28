"""How well each joiner keeps up with their own plan. For HR only, never shown to joiners.

People are at different points of the same plan, so counting finished steps would reward whoever
has the easiest ones so far. Instead:

1. Only steps the joiner could have finished count: their own, already due or done, and not
   waiting on someone else.
2. A harder step counts for more, and one finished late counts for half.
3. A short record is pulled towards the middle, so a few easy days cannot beat two good months.
"""

from collections.abc import Sequence
from datetime import date
from zoneinfo import ZoneInfo

from app.models import OnboardingAssignment, TaskInstance
from app.models.enums import TaskParty, TaskStatus
from app.schemas.hr import PersonProgressOut
from app.services.progress import current_day, is_overdue, waiting_on

# Before this day there is too little work to compare.
COMPARED_FROM_DAY = 7
LATE_CREDIT = 0.5
# As much effort as one checked step and one easy one, assumed half done.
STEADY_EFFORT, STEADY_SHARE = 4, 0.5
_HANDED_IN = {TaskStatus.SUBMITTED, TaskStatus.COMPLETED}


def effort(task: TaskInstance) -> int:
    """Paperwork, the first day and check-ins are light. Work that someone checks is hardest."""
    step = task.definition
    if step.due_day <= 1 or step.survey_checkpoint is not None:
        return 1
    return 3 if step.requires_review else 2


def _credit(task: TaskInstance, zone: ZoneInfo) -> float:
    if task.status not in _HANDED_IN:
        return 0
    # The day the joiner handed it in, not the day someone got round to checking it.
    finished = task.submitted_at or task.completed_at
    if finished is None or finished.astimezone(zone).date() <= task.due_date:
        return 1
    return LATE_CREDIT


def score(tasks: list[TaskInstance], today: date, zone: ZoneInfo) -> int:
    counted = [
        t
        for t in tasks
        if t.status in _HANDED_IN or (is_overdue(t, today) and waiting_on(t) == TaskParty.JOINER)
    ]
    possible = sum(effort(t) for t in counted)
    earned = sum(effort(t) * _credit(t, zone) for t in counted)
    return round(100 * (earned + STEADY_EFFORT * STEADY_SHARE) / (possible + STEADY_EFFORT))


def progress_of(assignment: OnboardingAssignment, today: date, zone: ZoneInfo) -> PersonProgressOut:
    own = [t for t in assignment.tasks if t.definition.responsible == TaskParty.JOINER]
    waiting = [t for t in own if waiting_on(t) == TaskParty.JOINER and t.due_date <= today]
    day = current_day(assignment.joining_date, today)
    return PersonProgressOut(
        assignment_id=assignment.id,
        full_name=assignment.employee.full_name,
        photo_id=assignment.employee.photo_id,
        role=assignment.employee.designation,
        current_day=day,
        joining_date=assignment.joining_date,
        steps=len(own),
        done=sum(t.status in _HANDED_IN for t in own),
        due=len(waiting),
        late=sum(is_overdue(t, today) for t in waiting),
        score=score(own, today, zone) if day >= COMPARED_FROM_DAY else None,
    )


def compare(
    joiners: Sequence[OnboardingAssignment], today: date, zone: ZoneInfo
) -> list[PersonProgressOut]:
    """Whoever needs the most help first. People who have just started come last, unscored."""
    people = [progress_of(a, today, zone) for a in joiners]
    return sorted(
        people, key=lambda p: (p.score is None, p.score or 0, -p.late, p.full_name.casefold())
    )
