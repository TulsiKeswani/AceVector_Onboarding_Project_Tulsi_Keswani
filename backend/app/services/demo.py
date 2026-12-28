"""Live changes for a walkthrough. Available only when DEMO_CONTROLS is on; always audited."""

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import InvalidRequestError
from app.core.settings import Settings
from app.models import OnboardingAssignment, PulseSurvey, TaskInstance
from app.models.enums import BlockerTag, SurveyVisibility, TaskStatus
from app.schemas.common import Saved
from app.schemas.hr import DemoOut, DemoPersonOut
from app.services import audit
from app.services.organisation import Joiners, one_joiner
from app.services.progress import current_day, is_overdue
from app.services.readiness import refresh_readiness

REASON = "Changed with the demo controls"
LOW_RATING = 2


def _training(assignment: OnboardingAssignment, today: date) -> TaskInstance | None:
    """Mandatory training that is not already overdue."""
    return next(
        (t for t in assignment.tasks if t.definition.is_compliance and not is_overdue(t, today)),
        None,
    )


def _can_rate_day_30(assignment: OnboardingAssignment, today: date) -> bool:
    """A later check-in would replace Day 30 as the latest answer."""
    return current_day(assignment.joining_date, today) >= 30 and not any(
        s.checkpoint_day > 30 or s.visibility == SurveyVisibility.HR_CONFIDENTIAL
        for s in assignment.surveys
    )


def choices(joiners: Joiners, today: date, *, ai_off: bool) -> DemoOut:
    def people(fits: Callable[[OnboardingAssignment], bool]) -> list[DemoPersonOut]:
        return [
            DemoPersonOut(assignment_id=a.id, full_name=a.employee.full_name)
            for a in joiners
            if fits(a)
        ]

    return DemoOut(
        ai_off=ai_off,
        missed_training=people(lambda a: _training(a, today) is not None),
        low_day_30=people(lambda a: _can_rate_day_30(a, today)),
    )


def miss_training(
    session: Session, actor: Actor, assignment_id: uuid.UUID, settings: Settings
) -> Saved:
    assignment = one_joiner(session, actor, assignment_id)
    today = settings.today()
    task = _training(assignment, today)
    if task is None:
        raise InvalidRequestError("This joiner's mandatory training is already overdue.")
    before = {"status": task.status.value, "due_date": task.due_date.isoformat()}
    task.status, task.due_date = TaskStatus.NOT_STARTED, today - timedelta(days=1)
    task.submitted_at = task.completed_at = task.completed_by = None
    task.submission_note = task.submission_link = None
    # The session was held and they missed it. Without a time, it would be HR who is late.
    if task.session_at is None or task.session_at > datetime.now(UTC):
        task.session_at, task.session_place = (
            datetime.now(UTC) - timedelta(days=1),
            "Sample session",
        )
    after = {"status": task.status.value, "due_date": task.due_date.isoformat()}
    audit.record(session, actor, "task", task.id, "demo", before=before, after=after, reason=REASON)
    session.flush()
    refresh_readiness(session, assignment, settings)
    return Saved(id=task.id, status="overdue")


def low_day_30(
    session: Session, actor: Actor, assignment_id: uuid.UUID, settings: Settings
) -> Saved:
    assignment = one_joiner(session, actor, assignment_id)
    if not _can_rate_day_30(assignment, settings.today()):
        raise InvalidRequestError("Choose someone past Day 30 with no later check-in.")
    survey = next((s for s in assignment.surveys if s.checkpoint_day == 30), None)
    if survey is None:
        survey = PulseSurvey(checkpoint_day=30, rating=LOW_RATING)
        assignment.surveys.append(survey)
    survey.rating, survey.blocker_tag = LOW_RATING, BlockerTag.MISSING_SUPPORT
    survey.visibility = SurveyVisibility.SHARE_WITH_HR
    survey.comment = "Sample answer from the demo controls: I need more support."
    for task in assignment.tasks:
        if task.definition.survey_checkpoint == 30 and task.status != TaskStatus.COMPLETED:
            task.status, task.completed_at = TaskStatus.COMPLETED, datetime.now(UTC)
            task.completed_by = assignment.employee_id
    session.flush()
    audit.record(session, actor, "survey", survey.id, "demo", reason=REASON)
    refresh_readiness(session, assignment, settings)
    return Saved(id=survey.id, status="saved")
