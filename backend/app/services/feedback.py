"""What check-ins teach the company, without giving anyone away.

HR and managers read the same kind of page: the score, what makes onboarding hard, and what joiners
wrote without their name. Only HR reads those comments, because a team is small enough to guess.
"""

import uuid
from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.settings import Settings
from app.models import Feedback, OnboardingAssignment, PulseSurvey, TaskInstance
from app.models.enums import BlockerTag, SurveyVisibility, TaskParty
from app.schemas.feedback import FeedbackInsightsOut, ReasonOut
from app.services import team
from app.services.progress import current_day, is_overdue, waiting_on
from app.services.survey_insights import Answer, named_blockers, summarise

# Own late steps at once that mean too much to do, and when a first feedback should be there.
PILED_UP, FEEDBACK_BY_DAY = 3, 7
# Enough to see what is going on now.
MAX_COMMENTS = 30
UNNAMED = {SurveyVisibility.PRIVATE, SurveyVisibility.ANONYMOUS}


@dataclass(frozen=True)
class Voice:
    """One joiner, as far as the reader may know about them."""

    joining_date: date
    tasks: Sequence[TaskInstance]
    latest: PulseSurvey | None
    has_feedback: bool


def answer(survey: PulseSurvey) -> Answer:
    return Answer(survey.rating, survey.visibility in UNNAMED, survey.blocker_tag)


def missed_session(task: TaskInstance, today: date) -> bool:
    """Time a manager or buddy should have spent with someone who has already joined."""
    definition = task.definition
    with_people = definition.responsible in {TaskParty.MANAGER, TaskParty.BUDDY}
    return with_people and definition.due_day > 0 and is_overdue(task, today)


def _signs(voice: Voice, today: date) -> set[BlockerTag]:
    """What in this plan could make onboarding hard. Never looks at a check-in."""
    late = [t for t in voice.tasks if is_overdue(t, today)]
    waits = Counter(waiting_on(t) for t in late)
    signs = {
        BlockerTag.MISSING_SUPPORT: any(missed_session(t, today) for t in late),
        BlockerTag.ACCESS_DELAY: waits[TaskParty.IT] > 0,
        BlockerTag.WORKLOAD: waits[TaskParty.JOINER] >= PILED_UP,
        BlockerTag.UNCLEAR_EXPECTATIONS: not voice.has_feedback
        and current_day(voice.joining_date, today) > FEEDBACK_BY_DAY,
    }
    return {theme for theme, seen in signs.items() if seen}


def reasons(voices: Sequence[Voice], minimum: int, today: date) -> list[ReasonOut]:
    seen = Counter(sign for v in voices for sign in _signs(v, today))
    surveys = [v.latest for v in voices if v.latest]
    named = named_blockers([answer(s) for s in surveys], minimum)
    # The reader can already open these answers, so their number gives nothing away.
    shared = Counter(
        s.blocker_tag for s in surveys if s.visibility == SurveyVisibility.SHARE_WITH_HR
    )
    found = [
        ReasonOut(theme=theme, named=theme in named, shared=shared[theme], joiners=seen[theme])
        for theme in BlockerTag
        if theme != BlockerTag.NONE and (theme in named or shared[theme] or seen[theme])
    ]
    return sorted(found, key=lambda r: (not r.named, -r.shared, -r.joiners))


def given_feedback(
    session: Session, joiners: Sequence[OnboardingAssignment]
) -> dict[uuid.UUID, int]:
    """How much feedback each joiner has had from their manager."""
    rows = session.execute(
        select(Feedback.assignment_id, func.count())
        .where(Feedback.assignment_id.in_([a.id for a in joiners]))
        .group_by(Feedback.assignment_id)
    )
    return {assignment_id: count for assignment_id, count in rows}


def hr_voices(
    joiners: Sequence[OnboardingAssignment], with_feedback: Collection[uuid.UUID]
) -> list[Voice]:
    return [
        Voice(a.joining_date, a.tasks, a.surveys[-1] if a.surveys else None, a.id in with_feedback)
        for a in joiners
    ]


def _manager_voices(
    joiners: Sequence[OnboardingAssignment], with_feedback: Collection[uuid.UUID]
) -> list[Voice]:
    """Without confidential check-ins and check-in steps, so nothing here hints that one exists."""
    found = []
    for a in joiners:
        known = team.known_surveys(a)
        latest = known[-1] if known else None
        found.append(Voice(a.joining_date, team.manager_steps(a), latest, a.id in with_feedback))
    return found


def _insights(
    voices: Sequence[Voice], comments: list[str] | None, settings: Settings
) -> FeedbackInsightsOut:
    minimum = settings.survey_min_cohort
    answers = [answer(v.latest) for v in voices if v.latest]
    return FeedbackInsightsOut(
        joiners=len(voices),
        responses=len(answers),
        min_responses=minimum,
        average=summarise({"all": answers}, minimum).overall,
        reasons=reasons(voices, minimum, settings.today()),
        comments=comments,
    )


def unnamed_comments(session: Session, minimum: int) -> list[str]:
    """What joiners wrote without their name, newest first.

    Comments come out in groups, each from at least `minimum` people. One by one, HR could match a
    new comment with the person who has just sent a check-in. People who left still count, or the
    groups would change when someone is removed and show whose comment went.
    """
    rows = session.execute(
        select(PulseSurvey.assignment_id, PulseSurvey.id, PulseSurvey.comment)
        .where(
            PulseSurvey.visibility == SurveyVisibility.ANONYMOUS, PulseSurvey.comment.is_not(None)
        )
        .order_by(PulseSurvey.created_at, PulseSurvey.id)
    )
    ready: list[list[str]] = []
    group: list[tuple[uuid.UUID, uuid.UUID, str]] = []
    for person, survey_id, comment in rows:
        group.append((person, survey_id, comment or ""))
        if len({p for p, _, _ in group}) >= minimum:
            # By their random id, so the order does not tell who was first.
            ready.append([text for _, _, text in sorted(group, key=lambda row: row[1])])
            group = []
    return [text for texts in reversed(ready) for text in texts][:MAX_COMMENTS]


def for_hr(
    session: Session, joiners: Sequence[OnboardingAssignment], settings: Settings
) -> FeedbackInsightsOut:
    voices = hr_voices(joiners, given_feedback(session, joiners))
    return _insights(voices, unnamed_comments(session, settings.survey_min_cohort), settings)


def for_manager(session: Session, actor: Actor, settings: Settings) -> FeedbackInsightsOut:
    joiners = team.team(session, actor)
    return _insights(_manager_voices(joiners, given_feedback(session, joiners)), None, settings)
