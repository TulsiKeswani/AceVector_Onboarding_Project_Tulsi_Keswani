"""What a manager sees and sends, for their own joiners only."""

import uuid
from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, model_validator

from app.models.enums import (
    AlertStatus,
    BlockerTag,
    InterventionType,
    Phase,
    ReadinessBand,
    ReviewRating,
)
from app.schemas.assistant import Source
from app.schemas.common import LongText, RequestModel, ShortText
from app.schemas.joiner import InterventionOut, SharedFeedbackOut, SharedItemOut, TaskOut
from app.services.risk import SignalCode


class SignalOut(BaseModel):
    code: SignalCode
    detail: str
    # The tasks behind this signal, so the reason can be checked. Both lists have the same order.
    tasks: list[str]
    task_ids: list[uuid.UUID] = []


class NextStepOut(BaseModel):
    """One thing the manager can do for a joiner, in words that say what to do."""

    text: str
    # What the words name, so that an answer built from them can be checked.
    verb: str
    titles: list[str] = []
    task_id: uuid.UUID | None = None
    opens: Literal["task", "buddy", "one_on_one"] = "task"


class JoinerCardOut(BaseModel):
    assignment_id: uuid.UUID
    full_name: str
    designation: str
    joining_date: date
    current_day: int
    phase: Phase
    completion_percent: int
    expected_percent: int
    band: ReadinessBand
    signals: list[SignalOut]
    overdue_joiner: int
    overdue_others: int
    # Those of the others that wait on this manager.
    overdue_you: int
    # The most useful one first.
    next_steps: list[NextStepOut]
    buddy_name: str | None
    alert_status: AlertStatus | None


class NextMeetingOut(BaseModel):
    assignment_id: uuid.UUID
    joiner_name: str
    scheduled_at: datetime


class TeamFiguresOut(BaseModel):
    joiners: int
    # Empty when there are no joiners, because an average of nobody is not 0%.
    average_progress: int | None
    overdue: int
    upcoming_one_on_ones: int
    next_one_on_one: NextMeetingOut | None


class ActionItemOut(BaseModel):
    """Something only the manager can move forward."""

    kind: Literal[
        "review",
        "link",
        "session",
        "held",
        "task",
        "assign_buddy",
        "plan_one_on_one",
        "finish_one_on_one",
        "write_review",
    ]
    assignment_id: uuid.UUID
    joiner_name: str
    task_id: uuid.UUID | None
    title: str
    # What the plan says the manager gives for this step, by name.
    missing: list[str] = []
    due_date: date | None
    is_overdue: bool
    support_id: uuid.UUID | None = None


class ReviewOut(BaseModel):
    """One joiner's 90 days in facts, and the manager's opinion once it is written."""

    assignment_id: uuid.UUID
    full_name: str
    designation: str
    department: str
    manager_name: str
    current_day: int
    # The joiner's own steps, and how many they have handed in.
    steps: int
    done: int
    on_time: int
    late_own: int
    late_others: int
    # Steps that someone checks.
    checked: int
    approved_first_time: int
    changes_asked: int
    training: int
    training_done: int
    sessions: int
    sessions_attended: int
    sessions_missed: int
    one_on_ones: int
    buddy_calls: int
    rating: ReviewRating | None
    summary: str | None
    written_by: str | None
    updated_at: datetime | None


class NextReviewOut(BaseModel):
    full_name: str
    opens_on: date


class ReviewsOut(BaseModel):
    people: list[ReviewOut]
    # Whose review opens next, so an empty page still says something.
    next: NextReviewOut | None


class ReviewIn(RequestModel):
    rating: ReviewRating
    summary: ShortText


class AlertOut(BaseModel):
    id: uuid.UUID
    assignment_id: uuid.UUID
    joiner_name: str
    band: ReadinessBand
    status: AlertStatus
    signals: list[SignalOut]
    created_at: datetime
    resolution_note: str | None
    resolved_at: datetime | None


class SurveyAnswerOut(BaseModel):
    """A private one says only that it was sent. A confidential one is never in the list."""

    checkpoint_day: int
    created_at: datetime
    rating: int | None = None
    blocker_tag: BlockerTag | None = None
    comment: str | None = None


class ManagerFeedbackOut(SharedFeedbackOut):
    shared_with_joiner: bool


class ManagerInterventionOut(InterventionOut):
    private_note: str | None
    # Notes belong to the manager who planned the 1:1, even after the joiner moves teams.
    can_write_note: bool


class HistoryOut(BaseModel):
    id: uuid.UUID
    at: datetime
    who: str
    # "joiner" and "buddy" both sign in as "employee"; the system acts by itself.
    role: str
    action: str
    task_title: str
    status_before: str | None
    status_after: str | None
    reason: str | None


class LinkIn(RequestModel):
    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)]
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""


class MaterialLinkIn(RequestModel):
    """One thing the plan asks for, by its name there."""

    title: Annotated[str, StringConstraints(min_length=2, max_length=100)]
    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)]


class LinksIn(RequestModel):
    links: list[LinkIn] = Field(min_length=1, max_length=10)
    # Empty when they are for the whole plan.
    task_id: uuid.UUID | None = None


class FileDetails(BaseModel):
    """What makes two uploads the same request. The key covers the content."""

    task_id: uuid.UUID | None
    name: str
    title: str
    key: str


class JoinerDetailOut(JoinerCardOut):
    email: str
    department: str
    tasks: list[TaskOut]
    # Everything they were given, newest first.
    shared: list[SharedItemOut]
    can_share_files: bool
    alert: AlertOut | None
    surveys: list[SurveyAnswerOut]
    feedback: list[ManagerFeedbackOut]
    interventions: list[ManagerInterventionOut]
    history: list[HistoryOut]


class BuddyOptionOut(BaseModel):
    id: uuid.UUID
    full_name: str
    designation: str
    department: str
    # How many joiners they already support.
    supporting: int


class ManagerNoteOut(BaseModel):
    id: uuid.UUID
    author_name: str
    joiner_name: str | None
    body: str
    shared_with_joiner: bool
    created_at: datetime
    read: bool


class BuddyIn(RequestModel):
    buddy_id: uuid.UUID


class FeedbackIn(RequestModel):
    body: LongText
    rating: int | None = Field(default=None, ge=1, le=5, strict=True)
    shared_with_joiner: bool
    task_id: uuid.UUID | None = None


class InterventionIn(RequestModel):
    type: InterventionType
    message: LongText
    resource_url: str | None = Field(default=None, max_length=2048)
    scheduled_at: AwareDatetime | None = None


class OneOnOneIn(RequestModel):
    """Only what is sent changes. A note can be cleared, but a time can only be moved."""

    scheduled_at: AwareDatetime | None = None
    private_note: LongText | None = None

    @model_validator(mode="after")
    def _changes_something(self) -> Self:
        if self.scheduled_at is None and "private_note" not in self.model_fields_set:
            raise ValueError("Choose a new time or write a note")
        return self


class ResolveIn(RequestModel):
    note: LongText


class JoinerCitationOut(BaseModel):
    assignment_id: uuid.UUID
    name: str


class TeamAnswerOut(BaseModel):
    answer: str
    citations: list[JoinerCitationOut]
    source: Source
    degraded: bool
    requires_human_approval: Literal[True] = True


class SupportDraftOut(BaseModel):
    """A suggestion only. Nothing is saved until the manager sends it."""

    type: InterventionType
    message: str
    reason: str
    # The signals it is based on, with the tasks behind them.
    evidence: list[SignalOut]
    generated_at: datetime
    source: Source
    degraded: bool
    requires_human_approval: Literal[True] = True
