"""What HR sees and sends.

Coaching details and private survey answers never appear here. An answer appears only when the
joiner chose to share it with HR.
"""

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    Field,
    StringConstraints,
    model_validator,
)

from app.models.enums import (
    AlertStatus,
    BlockerTag,
    DelayCause,
    EscalationKind,
    EscalationStatus,
    InterventionStatus,
    InterventionType,
    InviteStatus,
    Phase,
    ReadinessBand,
    SurveyVisibility,
    TaskParty,
    TemplateStatus,
)
from app.schemas.assistant import Source
from app.schemas.common import Email, GivenBy, LongText, RequestModel, ShortText
from app.schemas.joiner import PhaseProgressOut, SharedItemOut, TaskOut
from app.schemas.manager import HistoryOut, SignalOut


class Stage(StrEnum):
    PRE_JOINING = "pre_joining"
    DAY_1_15 = "day_1_15"
    DAY_16_30 = "day_16_30"
    DAY_31_60 = "day_31_60"
    DAY_61_90 = "day_61_90"
    AFTER_90 = "after_90"


class Reason(RequestModel):
    reason: ShortText


class OwnerCountOut(BaseModel):
    """Overdue tasks, by who has to act next."""

    owner: TaskParty
    tasks: int
    joiners: int


class DelayReasonOut(BaseModel):
    cause: DelayCause
    steps: int


class HolderOut(BaseModel):
    """Someone that late steps wait on."""

    owner: TaskParty
    name: str
    steps: int
    oldest_days: int


class DayProgressOut(BaseModel):
    """How much of everyone's plan was done at the end of one day."""

    day: date
    percent: int
    planned: int
    joiners: int


class DepartmentOut(BaseModel):
    id: uuid.UUID
    name: str
    joiners: int
    completion_percent: int
    expected_percent: int
    completed: int
    overdue: int
    bands: dict[ReadinessBand, int]
    # The phase holding the most overdue work.
    slowest_phase: Phase | None
    completed_last_7_days: int
    completed_previous_7_days: int
    # Why its steps are late and who they wait on, most first.
    reasons: list[DelayReasonOut]
    held_by: list[HolderOut]
    # Oldest first.
    daily_progress: list[DayProgressOut]
    # None when too few people answered to show it safely.
    survey_average: float | None


class RatingReasonOut(BaseModel):
    """Something that may lower the check-in scores."""

    theme: BlockerTag
    # Enough joiners chose it in their check-in. How many is never said.
    named: bool
    # Joiners whose plan shows it. Counted from work records, not from anyone's answers.
    joiners: int


class SurveyInsightOut(BaseModel):
    """Everyone's latest check-in, as a group."""

    responses: int
    min_responses: int
    average: float | None
    # What joiners named comes first, then what affects the most of them.
    reasons: list[RatingReasonOut]


class FeedbackInsightOut(BaseModel):
    given: int
    joiners: int
    joiners_without: int


class PersonStepsOut(BaseModel):
    assignment_id: uuid.UUID
    full_name: str
    # Steps of the stage they are in now.
    completed: int
    total: int
    current_day: int
    # The stage they should have reached by now. Empty when they are where they should be.
    expected_phase: Phase | None


class StageStepsOut(PhaseProgressOut):
    """The people who are in one stage now. Together they add up to its totals."""

    # Most steps remaining first.
    people: list[PersonStepsOut]


class OverviewOut(BaseModel):
    active_joiners: int
    completion_percent: int
    expected_percent: int
    bands: dict[ReadinessBand, int]
    overdue: int
    overdue_by_owner: list[OwnerCountOut]
    without_buddy: int
    phases: list[StageStepsOut]
    # The steps of every joiner, whichever stage they are in.
    plan_phases: list[PhaseProgressOut]
    departments: list[DepartmentOut]
    surveys: SurveyInsightOut
    feedback: FeedbackInsightOut
    # Oldest first.
    daily_progress: list[DayProgressOut]
    # Open items about low check-ins that joiners chose to show HR.
    pulse_alerts: int
    pending_escalations: int


class HrJoinerOut(BaseModel):
    assignment_id: uuid.UUID
    full_name: str
    photo_id: uuid.UUID | None
    email: str
    designation: str
    department: str
    manager_id: uuid.UUID
    manager_name: str
    buddy_name: str | None
    joining_date: date
    current_day: int
    phase: Phase
    stage: Stage
    completion_percent: int
    expected_percent: int
    band: ReadinessBand
    phases: list[PhaseProgressOut]
    signals: list[SignalOut]
    overdue: int
    alert_status: AlertStatus | None


class SupportStatusOut(BaseModel):
    """That support happened, without what was said, unless it was a request for HR's help."""

    id: uuid.UUID
    type: InterventionType
    status: InterventionStatus
    scheduled_at: datetime | None
    created_at: datetime
    # Only for a request to IT or HR.
    message: str | None


class HrNoteSentOut(BaseModel):
    id: uuid.UUID
    author_name: str
    manager_name: str
    joiner_name: str | None
    body: str
    shared_with_joiner: bool
    created_at: datetime
    read: bool


class HrCheckInOut(BaseModel):
    """The answer is empty unless the joiner shared it with HR.

    A confidential one is also empty: opening it is a separate, recorded step.
    """

    id: uuid.UUID | None
    checkpoint_day: int
    state: Literal["submitted", "waiting", "upcoming"]
    visibility: SurveyVisibility | None
    submitted_at: datetime | None
    rating: int | None = None
    blocker_tag: BlockerTag | None = None
    comment: str | None = None


class ConfidentialAnswerOut(BaseModel):
    checkpoint_day: int
    rating: int
    blocker_tag: BlockerTag
    comment: str | None


class PrivateMessageOut(BaseModel):
    body: str


class HrCallIn(RequestModel):
    topic: ShortText
    starts_at: AwareDatetime
    # A room, or a link to join.
    place: ShortText


class HrCallOut(BaseModel):
    """The call that is planned now. Only HR and the joiner see it."""

    id: uuid.UUID
    topic: str
    starts_at: datetime
    place: str
    planned_by: str


class RecipientOut(BaseModel):
    """Someone HR can write to about a joiner's late steps, because the steps wait on them."""

    party: Literal[TaskParty.JOINER, TaskParty.MANAGER, TaskParty.BUDDY]
    name: str


class EscalationOut(BaseModel):
    id: uuid.UUID
    assignment_id: uuid.UUID
    joiner_name: str
    department: str
    manager_name: str
    kind: EscalationKind
    status: EscalationStatus
    severity: Literal["high", "medium"]
    # The manager must not hear about a confidential item, so its message goes to the joiner.
    confidential: bool
    send_to: TaskParty
    send_to_name: str
    receiver_id: uuid.UUID | None
    reason: str
    message: str
    tasks: list[str]
    survey_id: uuid.UUID | None
    source: str
    created_at: datetime
    updated_at: datetime
    sent_at: datetime | None
    sent_by: str | None
    decided_by: str | None
    decided_at: datetime | None
    resolution: str | None
    # A call planned with this joiner, whatever it is about.
    call: HrCallOut | None = None
    requires_human_approval: Literal[True] = True


class EscalationDraftOut(BaseModel):
    """A suggestion. Nothing is saved or sent until HR does it."""

    reason: str
    message: str
    evidence: list[str]
    source: Source
    degraded: bool
    generated_at: datetime
    requires_human_approval: Literal[True] = True


class EscalationIn(RequestModel):
    send_to: TaskParty = TaskParty.MANAGER
    reason: ShortText
    message: LongText
    # Set when the message is about one late step only.
    task_id: uuid.UUID | None = None
    # HR has read the words and sends them now, without a second approval.
    send_now: bool = False


class MessageIn(RequestModel):
    message: LongText


class ResolutionIn(RequestModel):
    note: LongText


class LateStepOut(BaseModel):
    """Why one step is late, and what HR can send to move it."""

    task_id: uuid.UUID
    cause: DelayCause
    owner: TaskParty
    owner_name: str
    days_late: int
    # Ready to send to `owner`. None when a message would not help, or the work is HR's own.
    message: str | None
    # When HR last wrote to `owner` about this step.
    messaged_at: datetime | None


class HrJoinerDetailOut(HrJoinerOut):
    phone: str | None
    buddy_id: uuid.UUID | None
    template_key: str
    # "activated" once the joiner has set a password.
    invite_status: InviteStatus | Literal["activated"]
    invite_sent_at: datetime | None
    can_sign_in: bool
    # What the manager and HR gave them, newest first.
    can_share_files: bool
    shared: list[SharedItemOut]
    call: HrCallOut | None
    check_ins: list[HrCheckInOut]
    escalations: list[EscalationOut]
    # What waits to be sent about them, as one message for each person.
    messages: list["MessageCardOut"]
    can_write_to: list[RecipientOut]
    tasks: list[TaskOut]
    # Mandatory steps first, then the latest.
    late: list[LateStepOut]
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
    # Why it is late. None when it is not.
    cause: DelayCause | None
    # When the manager last asked for this to move.
    reminded_at: datetime | None
    # True when HR itself has to act, including for IT, which has no sign-in.
    for_hr: bool
    # What HR has to add, such as a time or a file, even if the step waits on someone else.
    asked_of_hr: str | None


class MessagePartOut(BaseModel):
    """What one person has to know about one joiner, from every open item about it."""

    assignment_id: uuid.UUID
    joiner_name: str
    department: str
    send_to: TaskParty
    item_ids: list[uuid.UUID]
    message: str
    can_use_ai: bool


class MessageCardOut(BaseModel):
    """All that waits to be sent to one person. Nothing goes out until HR approves it."""

    # None when nobody has this part any more. It can then only be dismissed.
    receiver_id: uuid.UUID | None
    receiver_name: str
    urgent: bool
    parts: list[MessagePartOut]
    requires_human_approval: Literal[True] = True


Items = Annotated[list[uuid.UUID], Field(min_length=1, max_length=50)]


class MessagePartIn(RequestModel):
    item_ids: Items
    message: LongText


class MessagesSendIn(RequestModel):
    # Whoever HR saw on the card, so it never goes to a manager who came later.
    receiver_id: uuid.UUID
    parts: Annotated[list[MessagePartIn], Field(min_length=1, max_length=50)]


class MessagesDismissIn(RequestModel):
    item_ids: Items
    note: LongText


class SentMessageOut(BaseModel):
    id: uuid.UUID
    # None for something HR wrote directly, which has no outcome to follow.
    status: EscalationStatus | None
    receiver_name: str
    joiner_name: str | None
    assignment_id: uuid.UUID | None
    message: str
    confidential: bool
    shared_with_joiner: bool
    sent_at: datetime
    sent_by: str | None
    # None when it cannot be known.
    read: bool | None
    resolution: str | None


class ChoiceOut(BaseModel):
    id: uuid.UUID
    name: str


class ManagerChoiceOut(ChoiceOut):
    department_id: uuid.UUID


class BuddyChoiceOut(ChoiceOut):
    department_id: uuid.UUID
    designation: str
    # How many joiners they already support.
    supporting: int


DocumentName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)
]


class Material(RequestModel):
    """Something the joiner gets for a step. Decided once, in the plan.

    The company gives the same link or file to everyone, so it is added here. A manager or HR
    gives each joiner their own, so here it only has a name.
    """

    title: DocumentName
    given_by: GivenBy
    url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2048)] | None = None
    file_id: uuid.UUID | None = None
    # Filled in by the server.
    file_name: str | None = Field(default=None, max_length=200)
    size_bytes: int | None = None

    @model_validator(mode="after")
    def _has_what_it_needs(self) -> Self:
        added = (self.url is not None) + (self.file_id is not None)
        if self.given_by == "company" and added != 1:
            raise ValueError(f"Add the link or the file for “{self.title}”")
        if self.given_by != "company" and added:
            raise ValueError(f"“{self.title}” is given to each joiner, so add it for them later")
        return self


class TemplateTaskOut(BaseModel):
    id: uuid.UUID
    title: str
    summary: str
    steps: list[str]
    phase: Phase
    due_day: int
    responsible: TaskParty
    accountable: TaskParty
    consulted: list[TaskParty]
    informed: list[TaskParty]
    requires_review: bool
    is_compliance: bool
    materials: list[Material]
    needs_session: bool
    documents: list[str]
    survey_checkpoint: int | None
    guide: str | None
    # Written for this role, not one of the steps every new joiner gets.
    for_role: bool
    # What the person asking may do with this step.
    can_edit: bool
    can_remove: bool


class TemplateSummaryOut(BaseModel):
    id: uuid.UUID
    key: str
    designation: str
    status: TemplateStatus
    department_name: str | None
    manager_name: str | None
    steps: int
    joiners: int


class TemplateDeclineOut(BaseModel):
    manager_name: str
    note: str
    created_at: datetime


class PlanWriterOut(BaseModel):
    """A manager HR could ask, with the facts the suggested order is based on."""

    id: uuid.UUID
    name: str
    department_name: str
    in_department: bool
    # Drafts HR has already asked them for.
    plans_to_write: int
    joiners: int
    # A role they have guided or written a plan for that is close to this one.
    similar_role: str | None
    # They already said they cannot write this plan.
    declined: bool


class TemplateOut(TemplateSummaryOut):
    department_id: uuid.UUID | None
    manager_id: uuid.UUID | None
    brief: str | None
    note: str | None
    # Managers who could not write it, latest first. Only for HR.
    declines: list[TemplateDeclineOut]
    # Steps written for this role, not counting the ones every new joiner gets.
    role_steps: int
    can_edit: bool
    # Whether file storage is set up, so a file can be added for everyone.
    can_add_files: bool
    tasks: list[TemplateTaskOut]


RoleName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=2, max_length=120, pattern=r"^[^<>\r\n]+$"),
    AfterValidator(lambda name: " ".join(name.split())),
]


class TemplateRoleIn(RequestModel):
    designation: RoleName
    department_id: uuid.UUID
    brief: ShortText | None = None


class HandOverIn(RequestModel):
    manager_id: uuid.UUID
    note: ShortText | None = None


class NewTemplateIn(TemplateRoleIn):
    # Empty when HR fills in the plan.
    hand_over: HandOverIn | None = None


class DeclineTemplateIn(RequestModel):
    note: ShortText


class ReturnTemplateIn(RequestModel):
    note: ShortText | None = None


MAX_SMALL_STEPS = 8
SmallStep = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]


class TemplateTaskIn(RequestModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    summary: ShortText
    steps: list[SmallStep] = Field(default=[], max_length=MAX_SMALL_STEPS)
    due_day: int = Field(ge=-60, le=90)
    responsible: TaskParty
    accountable: Literal[TaskParty.MANAGER, TaskParty.HR]
    consulted: list[TaskParty] = Field(default=[], max_length=5)
    informed: list[TaskParty] = Field(default=[], max_length=5)
    is_compliance: bool = False
    requires_review: bool = False
    # What the joiner gets. A person who gives something is asked a few days before it is due.
    materials: list[Material] = Field(default=[], max_length=10)
    # Held at a set time. Whoever is accountable is asked to set it a few days before.
    needs_session: bool = False
    # Papers the joiner uploads. Whoever is accountable checks them.
    documents: list[DocumentName] = Field(default=[], max_length=10)

    @model_validator(mode="after")
    def _makes_sense(self) -> Self:
        if self.due_day == 0:
            raise ValueError("Day 1 is the first day, so there is no day 0")
        if self.requires_review and self.responsible == self.accountable:
            raise ValueError("Someone else must check the work, so choose a different owner")
        if self.documents:
            if self.responsible != TaskParty.JOINER or not self.requires_review:
                raise ValueError("Documents come from the new joiner, and someone must check them")
            if len({d.casefold() for d in self.documents}) < len(self.documents):
                raise ValueError("Name each document once")
        if len({m.title.casefold() for m in self.materials}) < len(self.materials):
            raise ValueError("Give each thing the joiner gets its own name")
        told = [*self.consulted, *self.informed]
        if len(set(told)) < len(told) or self.responsible in told:
            raise ValueError("Give each person one part only: responsible, consulted or informed")
        return self


class SeveralTasksIn(RequestModel):
    """The suggestions a person chose, as they left them."""

    tasks: list[TemplateTaskIn] = Field(min_length=1, max_length=10)


class IdeasIn(RequestModel):
    # Ideas already on the screen, so new ones are different.
    seen: list[Annotated[str, StringConstraints(max_length=200)]] = Field(default=[], max_length=40)


class IdeaOut(BaseModel):
    title: str
    summary: str
    steps: list[str]
    due_day: int
    responsible: TaskParty
    accountable: TaskParty
    consulted: list[TaskParty]
    informed: list[TaskParty]
    materials: list[Material] = []
    needs_session: bool = False
    requires_review: bool = False
    documents: list[str] = []
    # The role whose plan this step is from. Empty when the AI wrote it.
    from_role: str | None


class IdeasOut(BaseModel):
    ideas: list[IdeaOut]
    source: Source
    degraded: bool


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
    buddies: list[BuddyChoiceOut]
    templates: list[TemplateChoiceOut]
    # Made-up details for trying the form. Only where sample sign-in is on.
    sample: SampleJoinerOut | None = None


class InviteOut(BaseModel):
    """Shown once. Only a hash of the token is kept."""

    token: str
    expires_at: datetime


class InviteEmailOut(BaseModel):
    status: InviteStatus
    message: str


class PapersLeavingOut(BaseModel):
    """Someone whose joining papers are about to be deleted."""

    assignment_id: uuid.UUID
    full_name: str
    papers: int
    deletes_on: date
    # They were taken out of onboarding, so they have no page of their own.
    removed: bool


class CompanySettingsOut(BaseModel):
    keep_papers_days: int
    stores_files: bool
    daily_emails: bool
    can_email: bool
    # The sample accounts are open to everyone, so only listed addresses get email.
    emails_limited: bool
    # False for the sample account, which anyone may open.
    can_change: bool
    # In the next 7 days.
    leaving: list[PapersLeavingOut]


class KeepPapersTimeIn(RequestModel):
    days: Literal[30, 90, 180]


class DailyEmailsIn(RequestModel):
    on: bool


class KeepPapersIn(Reason):
    until: date


class RemovedJoinerOut(BaseModel):
    assignment_id: uuid.UUID
    full_name: str
    email: str
    designation: str
    department: str
    removed_at: datetime
    reason: str


Phone = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9][0-9 ()-]{5,17}[0-9]$")
]


class NewJoinerIn(RequestModel):
    full_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)
    ]
    email: Email
    department_id: uuid.UUID
    template_key: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    manager_id: uuid.UUID
    joining_date: date
    buddy_id: uuid.UUID | None = None
    phone: Phone | None = None
    send_invite: bool = True


class RemovalIn(Reason):
    pass


class OwnersIn(Reason):
    manager_id: uuid.UUID | None = None
    buddy_id: uuid.UUID | None = None


class SwitchTemplateIn(Reason):
    template_key: Annotated[str, StringConstraints(min_length=1, max_length=64)]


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


class BriefPointOut(BaseModel):
    text: str
    urgent: bool


class BriefOut(BaseModel):
    """The few things that matter most, most urgent first, without naming anyone."""

    points: list[BriefPointOut]
    citations: list[HrCitationOut]
    source: Source
    degraded: bool
    generated_at: datetime
    requires_human_approval: Literal[True] = True


class TodayFiguresOut(BaseModel):
    joiners: int
    on_track: int
    at_risk: int
    delayed: int
    late_steps: int
    # Joiners with mandatory training past its date.
    training_late: int
    # Late steps that a manager or buddy should have spent with a joiner.
    sessions_missed: int
    finished_today: int


class NeedOut(BaseModel):
    """Something only HR can move. A person always takes the action."""

    kind: Literal[
        "message",
        "check_in",
        "sign_up",
        "approval",
        "help",
        "session",
        "step",
        "attach",
        "follow_up",
        "call",
    ]
    assignment_id: uuid.UUID
    task_id: uuid.UUID | None = None
    joiner_name: str
    title: str
    detail: str
    confidential: bool = False
    urgent: bool


class StuckOut(BaseModel):
    """A joiner who needs help: what is missing or wrong, and who has to act."""

    assignment_id: uuid.UUID
    joiner_name: str
    band: ReadinessBand
    late_steps: int
    days_late: int
    # Mandatory training first, then the oldest.
    missing: list[str]
    training: list[str]
    training_days_late: int
    sessions: list[str]
    # Risks beside late steps, for people who may have no late step at all.
    notes: list[str]
    waiting_on: list[str]


class ComingUpOut(BaseModel):
    kind: Literal["joins", "review", "check_in", "training"]
    day: date
    assignment_id: uuid.UUID
    joiner_name: str
    title: str
    detail: str
    ready: bool


class PhotoIn(RequestModel):
    # The website shrinks the photo first. Base64 adds a third to the size.
    image: Annotated[str, StringConstraints(min_length=16, max_length=44_000)]


class TodayOut(BaseModel):
    day: date
    figures: TodayFiguresOut
    needs: list[NeedOut]
    stuck: list[StuckOut]
    coming_up: list[ComingUpOut]


class HomeOut(TodayOut):
    brief: BriefOut
    # Changes when the facts change, so the AI is asked again only then.
    version: str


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


class CompanyLinkIn(RequestModel):
    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)]


class NewCompanyLinkIn(CompanyLinkIn):
    title: DocumentName
    # Empty when it is not about one step.
    step_key: Annotated[str, StringConstraints(max_length=64)] | None = None


class HrCompanyDocumentOut(BaseModel):
    id: uuid.UUID
    title: str
    url: str | None
    file_name: str | None
    size_bytes: int | None
    changed_at: datetime
    changed_by: str
    step_title: str | None


class CompanyStepOut(BaseModel):
    key: str
    title: str


class CompanyDocumentsOut(BaseModel):
    documents: list[HrCompanyDocumentOut]
    # Steps that a document can belong to.
    steps: list[CompanyStepOut]
    can_add_files: bool
