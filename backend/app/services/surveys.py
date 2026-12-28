from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import ConflictError, InvalidRequestError
from app.core.settings import Settings
from app.models import OnboardingAssignment, PulseSurvey
from app.models.enums import TaskStatus
from app.schemas.common import Saved
from app.schemas.joiner import SurveyIn, SurveyOut
from app.services import audit
from app.services.journey import own_assignment, survey_is_open
from app.services.progress import due_date_for
from app.services.readiness import refresh_readiness

CHECKPOINTS = (7, 14, 30, 60, 90)


def list_surveys(session: Session, actor: Actor, settings: Settings) -> list[SurveyOut]:
    assignment = own_assignment(session, actor)
    submitted = {s.checkpoint_day: s for s in assignment.surveys}
    today = settings.today()
    result = []
    for day in CHECKPOINTS:
        answer = submitted.get(day)
        is_open = survey_is_open(assignment, day, today)
        result.append(
            SurveyOut(
                checkpoint_day=day,
                state="submitted" if answer else "open" if is_open else "upcoming",
                opens_on=due_date_for(assignment.joining_date, day),
                rating=answer.rating if answer else None,
                blocker_tag=answer.blocker_tag if answer else None,
                comment=answer.comment if answer else None,
                visibility=answer.visibility if answer else None,
            )
        )
    return result


def submit_survey(session: Session, actor: Actor, body: SurveyIn, settings: Settings) -> Saved:
    assignment = own_assignment(session, actor)
    # Two submissions at once wait for each other here.
    session.execute(
        select(OnboardingAssignment.id)
        .where(OnboardingAssignment.id == assignment.id)
        .with_for_update()
    )
    session.refresh(assignment, ["surveys"])
    if not survey_is_open(assignment, body.checkpoint_day, settings.today()):
        raise InvalidRequestError("This check-in is not open yet.")
    if any(s.checkpoint_day == body.checkpoint_day for s in assignment.surveys):
        raise ConflictError("You have already sent this check-in.")

    survey = PulseSurvey(**body.model_dump())
    assignment.surveys.append(survey)
    session.flush()
    audit.record(
        session, actor, "survey", survey.id, "submitted", after={"checkpoint": body.checkpoint_day}
    )

    # The Day 30 and Day 90 surveys are also tasks on the plan.
    for task in assignment.tasks:
        if (
            task.definition.survey_checkpoint == body.checkpoint_day
            and task.status != TaskStatus.COMPLETED
        ):
            before = {"status": task.status.value}
            task.status = TaskStatus.COMPLETED
            task.completed_at = datetime.now(UTC)
            task.completed_by = actor.id
            after = {"status": task.status.value}
            audit.record(session, actor, "task", task.id, "survey", before=before, after=after)
    session.flush()
    refresh_readiness(session, assignment, settings)
    return Saved(id=survey.id, status="submitted")
