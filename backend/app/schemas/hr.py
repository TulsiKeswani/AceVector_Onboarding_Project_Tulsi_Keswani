"""What HR sees and sends. Survey answers and coaching details never appear here."""

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

from app.models.enums import (
    AlertStatus,
    BlockerTag,
    InterventionStatus,
    InterventionType,
    Phase,
    ReadinessBand,
    TaskParty,
)
from app.schemas.assistant import Source
from app.schemas.common import Email, LongText, RequestModel
from app.schemas.joiner import PhaseProgressOut, TaskOut
from app.schemas.manager import HistoryOut, SignalOut


class OwnerCountOut(BaseModel):
    """Overdue tasks, by who has to act next."""

    owner: TaskParty
    tasks: int
    joiners: int


class DepartmentOut(BaseModel):
    id: uuid.UUID
    name: str
    joiners: int
    completion_percent: int
    expected_percent: int
    overdue: int
    bands: dict[ReadinessBand, int]
    # The phase holding the most overdue work.
    slowest_phase: Phase | None
    completed_last_7_days: int
    completed_previous_7_days: int
    # None when too few people answered to show it safely.
    survey_average: float | None


class SurveyInsightOut(BaseModel):
    """Everyone's latest check-in, as a group."""

    responses: int
    min_responses: int
    average: float | None
    # Only blockers that enough people named.
    blockers: list[BlockerTag]


class FeedbackInsightOut(BaseModel):
    given: int
    joiners: int
    joiners_without: int


class OverviewOut(BaseModel):
    active_joiners: int
    completion_percent: int
    expected_percent: int
    bands: dict[ReadinessBand, int]
    overdue: int
    overdue_by_owner: list[OwnerCountOut]
    without_buddy: int
    phases: list[PhaseProgressOut]
    departments: list[DepartmentOut]
    surveys: SurveyInsightOut
    feedback: FeedbackInsightOut


class HrJoinerOut(BaseModel):
    assignment_id: uuid.UUID
    full_name: str
    designation: str
    department: str
    manager_id: uuid.UUID
    manager_name: str
    buddy_name: str | None
    joining_date: date
    current_day: int
    phase: Phase
    completion_percent: int
    expected_percent: int
    band: ReadinessBand
    phases: list[PhaseProgressOut]
    signals: list[SignalOut]
    overdue: int
    alert_status: AlertStatus | None


class SupportStatusOut(BaseModel):
    """That support happened, without what was said."""

    id: uuid.UUID
    type: InterventionType
    status: InterventionStatus
    created_at: datetime


class HrNoteSentOut(BaseModel):
    id: uuid.UUID
    author_name: str
    manager_name: str
    joiner_name: str | None
    body: str
    shared_with_joiner: bool
    created_at: datetime
    read: bool


class HrJoinerDetailOut(HrJoinerOut):
    email: str
    can_sign_in: bool
    tasks: list[TaskOut]
    feedback_count: int
    support: list[SupportStatusOut]
    notes: list[HrNoteSentOut]
    history: list[HistoryOut]


class WorkItemOut(BaseModel):
    task_id: uuid.UUID
    assignment_id: uuid.UUID
    joiner_name: str
    department: str
    title: str
    owner: TaskParty
    owner_name: str
    is_compliance: bool
    due_date: date
    is_overdue: bool
    # True when HR itself has to act, including for IT, which has no sign-in.
    for_hr: bool


class SuggestedNoteOut(BaseModel):
    """A reminder prepared by rules. Nothing is sent until HR reviews and sends it."""

    assignment_id: uuid.UUID
    joiner_name: str
    manager_id: uuid.UUID
    manager_name: str
    reasons: list[str]
    draft: str
    last_note_at: datetime | None
    requires_human_approval: Literal[True] = True


class ChoiceOut(BaseModel):
    id: uuid.UUID
    name: str


class ManagerChoiceOut(ChoiceOut):
    department_id: uuid.UUID


class TemplateChoiceOut(BaseModel):
    key: str
    designation: str


class SampleJoinerOut(BaseModel):
    full_name: str
    email: str
    department_id: uuid.UUID
    template_key: str
    manager_id: uuid.UUID


class OptionsOut(BaseModel):
    departments: list[ChoiceOut]
    managers: list[ManagerChoiceOut]
    templates: list[TemplateChoiceOut]
    # Made-up details for trying the form. Only where sample sign-in is on.
    sample: SampleJoinerOut | None = None


class InviteOut(BaseModel):
    """Shown once. Only a hash of the token is kept."""

    token: str
    expires_at: datetime


class NewJoinerIn(RequestModel):
    full_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)
    ]
    email: Email
    department_id: uuid.UUID
    template_key: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    manager_id: uuid.UUID
    joining_date: date


class NoteIn(RequestModel):
    manager_id: uuid.UUID
    assignment_id: uuid.UUID | None = None
    body: LongText
    shared_with_joiner: bool = False


class HrCitationOut(BaseModel):
    """What an answer is based on. A joiner's can be opened."""

    text: str
    assignment_id: uuid.UUID | None


class HrAnswerOut(BaseModel):
    answer: str
    citations: list[HrCitationOut]
    source: Source
    degraded: bool
    requires_human_approval: Literal[True] = True


class HrSummaryOut(HrAnswerOut):
    actions: list[str]
    generated_at: datetime


class DemoPersonOut(BaseModel):
    assignment_id: uuid.UUID
    full_name: str


class DemoOut(BaseModel):
    """Which joiners each demo change can be tried on."""

    ai_off: bool
    missed_training: list[DemoPersonOut]
    low_day_30: list[DemoPersonOut]


class AiSwitchIn(RequestModel):
    off: bool
