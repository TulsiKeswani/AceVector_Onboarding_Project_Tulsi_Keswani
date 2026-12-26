"""What a manager sees and sends, for their own joiners only."""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

from app.models.enums import (
    AlertStatus,
    BlockerTag,
    InterventionType,
    Phase,
    ReadinessBand,
)
from app.schemas.assistant import Source
from app.schemas.common import LongText, RequestModel
from app.schemas.joiner import InterventionOut, SharedFeedbackOut, TaskOut
from app.services.risk import SignalCode


class SignalOut(BaseModel):
    code: SignalCode
    detail: str
    # Titles of the tasks behind this signal, so the reason can be checked.
    tasks: list[str]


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
    buddy_name: str | None
    alert_status: AlertStatus | None


class ActionItemOut(BaseModel):
    """Something only the manager can move forward."""

    kind: Literal["review", "link", "task", "assign_buddy"]
    assignment_id: uuid.UUID
    joiner_name: str
    task_id: uuid.UUID | None
    title: str
    due_date: date | None
    is_overdue: bool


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


class JoinerDetailOut(JoinerCardOut):
    email: str
    department: str
    tasks: list[TaskOut]
    alert: AlertOut | None
    surveys: list[SurveyAnswerOut]
    feedback: list[ManagerFeedbackOut]
    interventions: list[InterventionOut]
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
    evidence: list[str]
    source: Source
    degraded: bool
    requires_human_approval: Literal[True] = True
