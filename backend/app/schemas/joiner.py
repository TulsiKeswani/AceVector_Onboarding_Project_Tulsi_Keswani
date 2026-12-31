import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

from app.core.access import TaskAction
from app.models.enums import (
    BlockerTag,
    CallStatus,
    InterventionStatus,
    InterventionType,
    Phase,
    ResourceKind,
    SharedKind,
    SurveyVisibility,
    TaskParty,
    TaskStatus,
)
from app.schemas.common import GivenBy, LongText, RequestModel


class Pace(StrEnum):
    ON_PACE = "on_pace"
    CATCH_UP = "catch_up"
    WAITING = "waiting"


class ContactOut(BaseModel):
    relation: Literal["manager", "buddy", "hr", "it"]
    name: str


class ResourceOut(BaseModel):
    id: uuid.UUID
    title: str
    kind: ResourceKind
    content: str
    url: str | None


class SharedFeedbackOut(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID | None
    author_name: str
    body: str
    rating: int | None
    created_at: datetime


class MaterialOut(BaseModel):
    """Something the plan gives the joiner. The company's own can be opened from here."""

    title: str
    given_by: GivenBy
    url: str | None
    file_id: uuid.UUID | None
    file_name: str | None
    size_bytes: int | None
    given: bool
    # Whether the person looking is the one who gives it.
    can_give: bool


class CompanyDocumentOut(BaseModel):
    """A link or file that is the same for every role."""

    id: uuid.UUID
    title: str
    url: str | None
    file_name: str | None
    size_bytes: int | None
    changed_at: datetime
    # The step it belongs to, in the joiner's own plan.
    step_title: str | None
    # That step, when it also shows the document: only in plans that began after it was added.
    task_id: uuid.UUID | None


class DocumentOut(BaseModel):
    """A file from the joiner. `name` is the paper it was asked for as, if any."""

    id: uuid.UUID
    name: str | None
    file_name: str
    size_bytes: int
    created_at: datetime
    # The file itself is gone. This row says that it was received.
    deleted_at: datetime | None


class SubmissionOut(BaseModel):
    """What was sent for review. The note can be empty when documents were asked for."""

    note: str | None
    link: str | None
    submitted_at: datetime | None


class SessionOut(BaseModel):
    """When and where a step happens."""

    starts_at: datetime
    place: str


class PersonCardOut(BaseModel):
    full_name: str
    designation: str
    email: str


class SharedItemOut(BaseModel):
    """A file or link from the manager. A file is opened through the API, by id."""

    id: uuid.UUID
    kind: SharedKind
    title: str
    url: str | None
    file_name: str | None
    size_bytes: int | None
    created_at: datetime
    # Empty when it is for the whole plan.
    task_id: uuid.UUID | None
    task_title: str | None


class TaskOut(BaseModel):
    id: uuid.UUID
    title: str
    summary: str
    # The same task in smaller parts, if whoever planned it split it up.
    steps: list[str]
    phase: Phase
    status: TaskStatus
    due_date: date
    due_day: int
    completed_at: datetime | None
    is_overdue: bool
    is_compliance: bool
    requires_review: bool
    survey_checkpoint: int | None
    responsible: TaskParty
    # Who makes sure it gets done.
    accountable: TaskParty
    waiting_on: TaskParty | None
    # What the step gives the joiner, as decided in the plan.
    materials: list[MaterialOut]
    shared: list[SharedItemOut]
    link_requested: bool
    # Held at a set time. `session` stays empty until someone sets it.
    needs_session: bool
    session: SessionOut | None
    # Who marks a session as done once it was held. Empty when the joiner finishes the step.
    confirmed_by: TaskParty | None
    # When the manager last reminded whoever this waits on. Never shown to the joiner.
    reminded_at: datetime | None
    # Only for the person who did the work and whoever approves it.
    submission: SubmissionOut | None
    # Papers this step asks the joiner for, and the files sent so far. The files are only listed
    # for the joiner and whoever checks them.
    documents_needed: list[str]
    documents: list[DocumentOut]
    can_add_files: bool
    contacts: list[ContactOut]
    resource: ResourceOut | None
    feedback: list[SharedFeedbackOut]
    actions: list[TaskAction]


SeenSection = Literal["manager", "buddy", "hr"]


class NewItemOut(BaseModel):
    """Something that arrived and was not looked at yet. `section` is where it is."""

    id: uuid.UUID
    section: Literal["files", "manager", "buddy", "hr"]
    title: str
    detail: str
    created_at: datetime
    task_id: uuid.UUID | None = None
    # Set for files and links, so they open straight away.
    shared: SharedItemOut | None = None


class PhaseProgressOut(BaseModel):
    phase: Phase
    completed: int
    total: int


class FocusOut(BaseModel):
    """The one thing to do next, chosen by rules."""

    title: str
    message: str
    task_id: uuid.UUID | None


class MeetingOut(BaseModel):
    """Something the joiner has to be at, whoever planned it."""

    id: uuid.UUID
    kind: Literal["session", "one_on_one", "buddy_call", "hr_call"]
    # The step it belongs to, if any.
    task_id: uuid.UUID | None = None
    title: str
    about: str | None = None
    starts_at: datetime
    ends_at: datetime | None = None
    place: str | None = None
    planned_by: str
    planned_by_role: TaskParty
    # Whose yes is still missing.
    waiting_for: str | None = None


class PapersNoticeOut(BaseModel):
    """What the joiner is told before they upload the first paper."""

    read: bool
    # Days after onboarding ends before the files are deleted.
    keep_days: int


class PapersNoticeIn(RequestModel):
    keep_days: int


class JourneyOut(BaseModel):
    full_name: str
    designation: str
    department: str
    joining_date: date
    manager: PersonCardOut
    buddy: PersonCardOut | None
    current_day: int
    phase: Phase
    completion_percent: int
    expected_percent: int
    pace: Pace
    phases: list[PhaseProgressOut]
    focus: FocusOut
    meetings: list[MeetingOut]
    papers: PapersNoticeOut
    tasks: list[TaskOut]


class InterventionOut(BaseModel):
    id: uuid.UUID
    type: InterventionType
    status: InterventionStatus
    message: str
    resource_url: str | None
    scheduled_at: datetime | None
    created_at: datetime


class HrNoteOut(BaseModel):
    id: uuid.UUID
    body: str
    created_at: datetime
    acknowledged: bool
    # Only HR and the joiner can read it.
    confidential: bool = False
    # Sent from HR's queue. Opening the page is enough, so it asks for no answer.
    from_queue: bool = False


class HrMessageOut(BaseModel):
    """What the joiner wrote to HR in private, and the answer."""

    id: uuid.UUID
    body: str
    created_at: datetime
    reply: str | None
    replied_by: str | None
    replied_at: datetime | None
    closed: bool


class SupportOut(BaseModel):
    manager: PersonCardOut
    buddy: PersonCardOut | None
    interventions: list[InterventionOut]
    feedback: list[SharedFeedbackOut]
    hr_notes: list[HrNoteOut]
    hr_messages: list[HrMessageOut]


class QuestionOut(BaseModel):
    id: uuid.UUID
    question: str
    answer: str | None
    created_at: datetime


class SlotOut(BaseModel):
    id: uuid.UUID
    starts_at: datetime
    ends_at: datetime


class CallOut(BaseModel):
    id: uuid.UUID
    status: CallStatus
    starts_at: datetime
    ends_at: datetime


class BuddyThreadOut(BaseModel):
    questions: list[QuestionOut]
    calls: list[CallOut]
    open_slots: list[SlotOut]


class SurveyOut(BaseModel):
    checkpoint_day: int
    state: Literal["submitted", "open", "upcoming"]
    opens_on: date
    rating: int | None
    blocker_tag: BlockerTag | None
    comment: str | None
    visibility: SurveyVisibility | None


class BuddyMessageOut(BaseModel):
    """What HR sent this buddy about their own part."""

    id: uuid.UUID
    body: str
    sent_at: datetime


class MentoredJoinerOut(BaseModel):
    """All a buddy may see: no progress figures, ratings, feedback or alerts."""

    assignment_id: uuid.UUID
    full_name: str
    designation: str
    current_day: int
    tasks: list[TaskOut]
    questions: list[QuestionOut]
    calls: list[CallOut]
    from_hr: list[BuddyMessageOut]


class MentoringOut(BaseModel):
    joiners: list[MentoredJoinerOut]
    slots: list[SlotOut]


class TaskActionIn(RequestModel):
    """`text` is what was done (submit), feedback (request changes), or else the reason."""

    text: LongText | None = None
    link: str | None = Field(default=None, max_length=2048)
    due_date: date | None = None
    status: TaskStatus | None = None
    session_at: AwareDatetime | None = None
    place: str | None = Field(default=None, max_length=500)


class QuestionIn(RequestModel):
    question: LongText


class HrMessageIn(RequestModel):
    message: LongText


class AnswerIn(RequestModel):
    answer: LongText


class CallIn(RequestModel):
    slot_id: uuid.UUID


class SlotIn(RequestModel):
    starts_at: AwareDatetime
    minutes: Literal[15, 30, 45, 60] = 30


class SurveyIn(RequestModel):
    checkpoint_day: Literal[7, 14, 30, 60, 90]
    rating: int = Field(ge=1, le=5, strict=True)
    blocker_tag: BlockerTag = BlockerTag.NONE
    comment: LongText | None = None
    # Always the joiner's own choice, so nothing is chosen for them.
    visibility: Literal[
        SurveyVisibility.SHARE_WITH_HR,
        SurveyVisibility.HR_CONFIDENTIAL,
        SurveyVisibility.ANONYMOUS,
    ]
