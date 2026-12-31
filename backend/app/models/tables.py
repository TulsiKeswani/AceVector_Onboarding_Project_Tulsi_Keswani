import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, RecordMixin, enum_type
from app.models.enums import (
    AlertStatus,
    AssignmentStatus,
    BlockerTag,
    CallStatus,
    EscalationKind,
    EscalationStatus,
    HrCallStatus,
    InterventionStatus,
    InterventionType,
    InviteStatus,
    Phase,
    ReadinessBand,
    ResourceKind,
    ReviewRating,
    SharedKind,
    SurveyVisibility,
    TaskParty,
    TaskStatus,
    TemplateStatus,
    UserRole,
)


class Department(RecordMixin, Base):
    __tablename__ = "departments"

    name: Mapped[str] = mapped_column(String(100), unique=True)


class Photo(RecordMixin, Base):
    """Kept apart from people, so reading a list of people never loads their photos."""

    __tablename__ = "photos"

    content: Mapped[bytes]
    kind: Mapped[str] = mapped_column(String(32))


class User(RecordMixin, Base):
    """A person. `role` grants access; `department` is only where they work."""

    __tablename__ = "users"
    __table_args__ = (CheckConstraint("email = lower(email)", name="email_lowercase"),)

    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[UserRole] = mapped_column(enum_type(UserRole, "role"))
    department_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("departments.id"), index=True)
    designation: Mapped[str] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(default=True)
    # Empty until the person sets a password; they cannot sign in before that.
    password_hash: Mapped[str | None] = mapped_column(String(255))
    # Sign-ins from before this moment no longer work.
    password_set_at: Mapped[datetime | None]
    # The open invite link, stored as a hash like a password.
    invite_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    invite_expires_at: Mapped[datetime | None]
    invite_status: Mapped[InviteStatus] = mapped_column(
        enum_type(InviteStatus, "invite_status"),
        default=InviteStatus.NOT_SENT,
        server_default=InviteStatus.NOT_SENT.value,
    )
    invite_sent_at: Mapped[datetime | None]
    phone: Mapped[str | None] = mapped_column(String(20))
    photo_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("photos.id"), unique=True)
    # How an HR person arranged their Home page. Empty means the usual one.
    home_layout: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))

    department: Mapped[Department] = relationship()


class RaciTemplate(RecordMixin, Base):
    __tablename__ = "raci_templates"
    __table_args__ = (
        Index("uq_raci_templates_role", text("lower(designation)"), unique=True),
        CheckConstraint(
            "status <> 'with_manager' OR manager_id IS NOT NULL", name="manager_is_named"
        ),
    )

    key: Mapped[str] = mapped_column(String(64), unique=True)
    designation: Mapped[str] = mapped_column(String(120))
    status: Mapped[TemplateStatus] = mapped_column(
        enum_type(TemplateStatus, "status"),
        default=TemplateStatus.PUBLISHED,
        server_default=TemplateStatus.PUBLISHED.value,
    )
    # Empty for the roles the platform starts with.
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id"))
    # What the role does, in HR's words. The AI bases its ideas on it.
    brief: Mapped[str | None] = mapped_column(String(500))
    # The hiring manager HR asked to fill in the draft, and the latest message between them.
    manager_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    note: Mapped[str | None] = mapped_column(String(500))

    department: Mapped[Department | None] = relationship()
    manager: Mapped[User | None] = relationship()

    # What a new joiner gets today. Replaced versions stay for the joiners who already have them.
    tasks: Mapped[list["TemplateTask"]] = relationship(
        primaryjoin="and_(RaciTemplate.id == TemplateTask.template_id, "
        "TemplateTask.retired_at.is_(None))",
        order_by="TemplateTask.position",
        viewonly=True,
    )


class TemplateDecline(RecordMixin, Base):
    """A manager told HR why they could not write a plan. Only HR reads it."""

    __tablename__ = "template_declines"

    template_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("raci_templates.id", ondelete="CASCADE"), index=True
    )
    manager_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str] = mapped_column(String(500))


class Resource(RecordMixin, Base):
    """Approved material. `content` is the only text the AI may cite."""

    __tablename__ = "resources"

    key: Mapped[str] = mapped_column(String(64), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    kind: Mapped[ResourceKind] = mapped_column(enum_type(ResourceKind, "kind"))
    content: Mapped[str] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(String(2048))
    # Empty means the resource is for everyone.
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("raci_templates.id"), index=True
    )


class TemplateTask(RecordMixin, Base):
    """One step of a template. Editing adds a new version, so plans in progress never change."""

    __tablename__ = "template_tasks"
    __table_args__ = (
        Index(
            "uq_template_tasks_current_key",
            "template_id",
            "key",
            unique=True,
            postgresql_where=text("retired_at IS NULL"),
        ),
        CheckConstraint("accountable IN ('manager', 'hr')", name="accountable_party"),
        CheckConstraint("NOT requires_review OR responsible <> accountable", name="no_self_review"),
        CheckConstraint("due_day BETWEEN -60 AND 90 AND due_day <> 0", name="due_day_range"),
    )

    template_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("raci_templates.id"))
    resource_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("resources.id"))
    key: Mapped[str] = mapped_column(String(64))
    position: Mapped[int]
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(Text)
    phase: Mapped[Phase] = mapped_column(enum_type(Phase, "phase"))
    responsible: Mapped[TaskParty] = mapped_column(enum_type(TaskParty, "responsible"))
    accountable: Mapped[TaskParty] = mapped_column(enum_type(TaskParty, "accountable"))
    due_day: Mapped[int]
    requires_review: Mapped[bool] = mapped_column(default=False)
    is_compliance: Mapped[bool] = mapped_column(default=False)
    # Held at a set time, which whoever is accountable chooses for each joiner.
    needs_session: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    survey_checkpoint: Mapped[int | None]
    # The C and I of RACI: asked for advice before, and told afterwards.
    consulted: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    informed: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    # The step split into smaller parts, in order. Empty when it is simple.
    steps: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    # What the joiner gets for the step: {title, given_by} and, when it is the same for everyone
    # (given_by company), its url or file. The rest is asked for by itself before the step is due.
    materials: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    # Papers the joiner has to upload, by name. Whoever is accountable checks them.
    documents: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    # Set when a newer version took its place.
    retired_at: Mapped[datetime | None]

    template: Mapped[RaciTemplate] = relationship()
    resource: Mapped[Resource | None] = relationship()


class OnboardingAssignment(RecordMixin, Base):
    __tablename__ = "onboarding_assignments"
    __table_args__ = (
        CheckConstraint("employee_id <> manager_id", name="not_own_manager"),
        CheckConstraint(
            "buddy_id IS NULL OR (buddy_id <> employee_id AND buddy_id <> manager_id)",
            name="separate_buddy",
        ),
        Index(
            "uq_onboarding_assignments_active_employee",
            "employee_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    manager_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    buddy_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    template_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("raci_templates.id"))
    joining_date: Mapped[date]
    status: Mapped[AssignmentStatus] = mapped_column(
        enum_type(AssignmentStatus, "status"), default=AssignmentStatus.ACTIVE
    )
    # When and why HR took them out of onboarding.
    removed_at: Mapped[datetime | None]
    removal_reason: Mapped[str | None] = mapped_column(String(500))
    # When the joiner read how the papers they upload are used.
    papers_notice_at: Mapped[datetime | None]
    # HR needs the papers until this day, however short the usual time is.
    keep_papers_until: Mapped[date | None]
    # When the joiner last looked at each part, to show what has arrived since.
    manager_seen_at: Mapped[datetime | None]
    buddy_seen_at: Mapped[datetime | None]
    hr_seen_at: Mapped[datetime | None]

    employee: Mapped[User] = relationship(foreign_keys=[employee_id])
    manager: Mapped[User] = relationship(foreign_keys=[manager_id])
    buddy: Mapped[User | None] = relationship(foreign_keys=[buddy_id])
    template: Mapped[RaciTemplate] = relationship()
    tasks: Mapped[list["TaskInstance"]] = relationship(back_populates="assignment")
    surveys: Mapped[list["PulseSurvey"]] = relationship(order_by="PulseSurvey.checkpoint_day")


class TemplateFile(RecordMixin, Base):
    """A file added to a plan once, for every joiner who gets the step."""

    __tablename__ = "template_files"

    template_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("raci_templates.id"), index=True)
    # Where the private file storage keeps it. Never sent to a browser.
    storage_key: Mapped[str] = mapped_column(String(200), unique=True)
    file_name: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int]


class CompanyDocument(RecordMixin, Base):
    """A link or file that HR adds once for the joiners of every role."""

    __tablename__ = "company_documents"
    __table_args__ = (
        CheckConstraint("(url IS NULL) <> (storage_key IS NULL)", name="link_or_file"),
        CheckConstraint(
            "storage_key IS NULL OR (file_name IS NOT NULL AND content_type IS NOT NULL"
            " AND size_bytes IS NOT NULL)",
            name="file_has_details",
        ),
        Index("uq_company_documents_title", text("lower(title)"), unique=True),
    )

    title: Mapped[str] = mapped_column(String(100))
    # The step it belongs to, in every plan that has it. Empty when it is only in Resources.
    step_key: Mapped[str | None] = mapped_column(String(64))
    url: Mapped[str | None] = mapped_column(String(2048))
    # Where the private file storage keeps it. Never sent to a browser.
    storage_key: Mapped[str | None] = mapped_column(String(200), unique=True)
    file_name: Mapped[str | None] = mapped_column(String(200))
    content_type: Mapped[str | None] = mapped_column(String(100))
    size_bytes: Mapped[int | None]
    changed_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    changed_at: Mapped[datetime] = mapped_column(server_default=func.now())


class TaskInstance(RecordMixin, Base):
    """A joiner's copy of a template task. Overdue is calculated, never stored."""

    __tablename__ = "task_instances"
    __table_args__ = (
        UniqueConstraint("assignment_id", "template_task_id"),
        CheckConstraint(
            "(status = 'completed') = (completed_at IS NOT NULL)", name="completed_at_matches"
        ),
        CheckConstraint(
            "submission_link IS NULL OR submission_link ~* '^https?://'",
            name="submission_link_is_http",
        ),
        CheckConstraint("(session_at IS NULL) = (session_place IS NULL)", name="session_has_place"),
        Index("ix_task_instances_status_due_date", "status", "due_date"),
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("onboarding_assignments.id"))
    template_task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("template_tasks.id"))
    status: Mapped[TaskStatus] = mapped_column(
        enum_type(TaskStatus, "status"), default=TaskStatus.NOT_STARTED
    )
    due_date: Mapped[date]
    link_requested_at: Mapped[datetime | None]
    session_at: Mapped[datetime | None]
    # A room, or the link to join.
    session_place: Mapped[str | None] = mapped_column(String(500))
    # When the manager last reminded whoever this waits on.
    reminded_at: Mapped[datetime | None]
    # Who that was, so the reminder is never shown to whoever has to act after them.
    reminded_party: Mapped[TaskParty | None] = mapped_column(enum_type(TaskParty, "reminded_party"))
    submitted_at: Mapped[datetime | None]
    # What was done, in the words of whoever sent it for review. Kept when changes are asked for.
    submission_note: Mapped[str | None] = mapped_column(String(2000))
    submission_link: Mapped[str | None] = mapped_column(String(2048))
    completed_at: Mapped[datetime | None]
    completed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    rework_count: Mapped[int] = mapped_column(default=0)
    # How often a session took place without the joiner.
    missed_sessions: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    override_reason: Mapped[str | None] = mapped_column(String(500))
    # The due date whose passing is already in the audit log, so it is logged once.
    overdue_logged_for: Mapped[date | None]

    assignment: Mapped[OnboardingAssignment] = relationship(back_populates="tasks")
    definition: Mapped[TemplateTask] = relationship()
    shared: Mapped[list["SharedItem"]] = relationship(order_by="SharedItem.created_at")
    documents: Mapped[list["JoinerDocument"]] = relationship(
        order_by="JoinerDocument.created_at", back_populates="task"
    )


class JoinerDocument(RecordMixin, Base):
    """A file the joiner uploaded for a step. Only they and whoever checks the step can open it."""

    __tablename__ = "joiner_documents"

    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("task_instances.id"), index=True)
    # Which of the papers asked for this is. Empty for other work on the step.
    name: Mapped[str | None] = mapped_column(String(100))
    # Where the private file storage keeps it. Never sent to a browser.
    storage_key: Mapped[str] = mapped_column(String(200), unique=True)
    file_name: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int]
    # The file is gone, and this row stays as the record that it was received.
    deleted_at: Mapped[datetime | None]

    task: Mapped[TaskInstance] = relationship(back_populates="documents")


class CompanySettings(Base):
    """One row with what HR has decided for everyone."""

    __tablename__ = "company_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="one_row"),
        CheckConstraint("keep_papers_days IN (30, 90, 180)", name="keep_papers_days"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # Days after onboarding ends before the joiner's papers are deleted.
    keep_papers_days: Mapped[int] = mapped_column(server_default=text("90"))
    papers_changed_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # One reminder email a day for whoever has something waiting.
    daily_emails: Mapped[bool] = mapped_column(server_default=text("false"))


class DailyEmail(Base):
    """Says that someone's reminder of a day was taken care of, so nobody gets two."""

    __tablename__ = "daily_emails"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)


class SharedItem(RecordMixin, Base):
    """A file or link given to one joiner, for one step or for the whole plan."""

    __tablename__ = "shared_items"
    __table_args__ = (
        CheckConstraint(
            "(kind = 'link') = (url IS NOT NULL) AND (url IS NULL OR url ~* '^https?://')",
            name="link_has_address",
        ),
        CheckConstraint(
            "(kind = 'file') = (storage_key IS NOT NULL AND file_name IS NOT NULL"
            " AND content_type IS NOT NULL AND size_bytes IS NOT NULL)",
            name="file_is_complete",
        ),
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("onboarding_assignments.id"), index=True
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("task_instances.id"), index=True)
    shared_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    # Which of the things the plan asks for this is, by title. Empty when it is an extra.
    answers: Mapped[str | None] = mapped_column(String(100))
    kind: Mapped[SharedKind] = mapped_column(enum_type(SharedKind, "kind"))
    title: Mapped[str] = mapped_column(String(200))
    url: Mapped[str | None] = mapped_column(String(2048))
    # Where the private file storage keeps it. Never sent to a browser.
    storage_key: Mapped[str | None] = mapped_column(String(200), unique=True)
    file_name: Mapped[str | None] = mapped_column(String(200))
    content_type: Mapped[str | None] = mapped_column(String(100))
    size_bytes: Mapped[int | None]
    # When the joiner first opened it.
    opened_at: Mapped[datetime | None]


class Feedback(RecordMixin, Base):
    __tablename__ = "feedback"
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),)

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("onboarding_assignments.id"), index=True
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("task_instances.id"))
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    rating: Mapped[int | None]
    body: Mapped[str] = mapped_column(String(2000))
    shared_with_joiner: Mapped[bool] = mapped_column(default=False)


class SupportIntervention(RecordMixin, Base):
    __tablename__ = "support_interventions"
    __table_args__ = (
        CheckConstraint(
            "private_note IS NULL OR type = 'one_on_one'", name="note_is_for_one_on_ones"
        ),
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("onboarding_assignments.id"), index=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    type: Mapped[InterventionType] = mapped_column(enum_type(InterventionType, "type"))
    status: Mapped[InterventionStatus] = mapped_column(
        enum_type(InterventionStatus, "status"), default=InterventionStatus.OPEN
    )
    message: Mapped[str] = mapped_column(String(2000))
    resource_url: Mapped[str | None] = mapped_column(String(2048))
    scheduled_at: Mapped[datetime | None]
    # For the manager who wrote it. Never shown to the joiner, HR or a later manager.
    private_note: Mapped[str | None] = mapped_column(String(2000))


class HrCall(RecordMixin, Base):
    """A call HR plans with a joiner. It must never reach their manager, who has no way to tell
    a routine call from one about something the joiner said in confidence."""

    __tablename__ = "hr_calls"
    __table_args__ = (
        Index(
            "uq_hr_calls_planned",
            "assignment_id",
            unique=True,
            postgresql_where=text("status = 'planned'"),
        ),
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("onboarding_assignments.id"), index=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    topic: Mapped[str] = mapped_column(String(500))
    starts_at: Mapped[datetime]
    place: Mapped[str] = mapped_column(String(500))
    status: Mapped[HrCallStatus] = mapped_column(
        enum_type(HrCallStatus, "status"), default=HrCallStatus.PLANNED
    )
    # When it was last moved or closed, so the joiner is told.
    changed_at: Mapped[datetime | None]


class BuddySlot(RecordMixin, Base):
    __tablename__ = "buddy_slots"
    __table_args__ = (
        UniqueConstraint("buddy_id", "starts_at"),
        CheckConstraint("ends_at > starts_at", name="positive_length"),
    )

    buddy_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]


class BuddyCall(RecordMixin, Base):
    __tablename__ = "buddy_calls"
    __table_args__ = (
        Index(
            "uq_buddy_calls_active_slot",
            "slot_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'confirmed')"),
        ),
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("onboarding_assignments.id"), index=True
    )
    slot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("buddy_slots.id"))
    status: Mapped[CallStatus] = mapped_column(
        enum_type(CallStatus, "status"), default=CallStatus.PENDING
    )
    responded_at: Mapped[datetime | None]


class BuddyQuestion(RecordMixin, Base):
    __tablename__ = "buddy_questions"

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("onboarding_assignments.id"), index=True
    )
    # The buddy it was sent to. A later buddy never sees it.
    buddy_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    question: Mapped[str] = mapped_column(String(2000))
    answer: Mapped[str | None] = mapped_column(String(2000))
    answered_at: Mapped[datetime | None]


class PulseSurvey(RecordMixin, Base):
    __tablename__ = "pulse_surveys"
    __table_args__ = (
        UniqueConstraint("assignment_id", "checkpoint_day"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
        CheckConstraint("checkpoint_day IN (7, 14, 30, 60, 90)", name="known_checkpoint"),
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("onboarding_assignments.id"))
    checkpoint_day: Mapped[int]
    rating: Mapped[int]
    blocker_tag: Mapped[BlockerTag] = mapped_column(
        enum_type(BlockerTag, "blocker_tag"), default=BlockerTag.NONE
    )
    comment: Mapped[str | None] = mapped_column(String(2000))
    visibility: Mapped[SurveyVisibility] = mapped_column(
        enum_type(SurveyVisibility, "visibility"),
        default=SurveyVisibility.PRIVATE,
        server_default=SurveyVisibility.PRIVATE.value,
    )


class JourneyReview(RecordMixin, Base):
    """What the manager thinks after the 90 days. HR reads it. The joiner does not see it."""

    __tablename__ = "journey_reviews"

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("onboarding_assignments.id"), unique=True
    )
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    rating: Mapped[ReviewRating] = mapped_column(enum_type(ReviewRating, "rating"))
    summary: Mapped[str] = mapped_column(String(500))
    updated_at: Mapped[datetime]


class RiskAlert(RecordMixin, Base):
    __tablename__ = "risk_alerts"
    __table_args__ = (
        Index(
            "uq_risk_alerts_active_assignment",
            "assignment_id",
            unique=True,
            postgresql_where=text("status <> 'resolved'"),
        ),
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("onboarding_assignments.id"), index=True
    )
    band: Mapped[ReadinessBand] = mapped_column(enum_type(ReadinessBand, "band"))
    signals: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    status: Mapped[AlertStatus] = mapped_column(
        enum_type(AlertStatus, "status"), default=AlertStatus.OPEN
    )
    resolution_note: Mapped[str | None] = mapped_column(String(2000))
    resolved_at: Mapped[datetime | None]


class HrManagerNote(RecordMixin, Base):
    __tablename__ = "hr_manager_notes"

    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    manager_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("onboarding_assignments.id"), index=True
    )
    body: Mapped[str] = mapped_column(String(2000))
    shared_with_joiner: Mapped[bool] = mapped_column(default=False)
    manager_read_at: Mapped[datetime | None]
    joiner_acknowledged_at: Mapped[datetime | None]


class Escalation(RecordMixin, Base):
    """Something HR should look at, with a drafted message. A person decides what happens.

    A confidential one is about an answer the joiner hid from their manager. It must never
    reach a manager, so it is only ever read through HR's own pages.
    """

    __tablename__ = "escalations"
    __table_args__ = (
        Index(
            "uq_escalations_open_kind",
            "assignment_id",
            "kind",
            "send_to",
            unique=True,
            postgresql_where=text(
                "status IN ('pending', 'sent') AND kind IN ('compliance_overdue', 'work_overdue')"
            ),
        ),
        Index("ix_escalations_status_created_at", "status", "created_at"),
        CheckConstraint("NOT confidential OR note_id IS NULL", name="confidential_has_no_note"),
        CheckConstraint(
            "NOT confidential OR send_to = 'joiner'", name="confidential_goes_to_joiner"
        ),
        CheckConstraint(
            "(kind = 'joiner_message') = (joiner_message IS NOT NULL) "
            "AND (joiner_message IS NULL OR confidential)",
            name="joiner_message_is_confidential",
        ),
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("onboarding_assignments.id"), index=True
    )
    kind: Mapped[EscalationKind] = mapped_column(enum_type(EscalationKind, "kind"))
    status: Mapped[EscalationStatus] = mapped_column(
        enum_type(EscalationStatus, "status"), default=EscalationStatus.PENDING
    )
    survey_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("pulse_surveys.id"), unique=True)
    confidential: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Who the message is for: the joiner, their manager or their buddy.
    send_to: Mapped[TaskParty] = mapped_column(enum_type(TaskParty, "send_to"))
    reason: Mapped[str] = mapped_column(String(500))
    message: Mapped[str] = mapped_column(String(2000))
    # The late tasks behind it, so the reason can be checked.
    task_ids: Mapped[list[str]] = mapped_column(JSONB, default=list)
    # Who wrote the message: rules, an AI service, or HR.
    source: Mapped[str] = mapped_column(String(32))
    updated_at: Mapped[datetime]
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None]
    # When the message went out, from whom, and to which person.
    sent_at: Mapped[datetime | None]
    sent_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    sent_to: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    # What the joiner wrote to HR in private. Lists never include it: opening it is recorded.
    joiner_message: Mapped[str | None] = mapped_column(String(2000))
    resolution: Mapped[str | None] = mapped_column(String(2000))
    # The note the manager received, when it was sent to them.
    note_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("hr_manager_notes.id"))

    survey: Mapped[PulseSurvey | None] = relationship()


class AuditLog(RecordMixin, Base):
    """Append-only; a database trigger rejects changes."""

    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_entity", "entity_type", "entity_id"),)

    # Empty when the system acted, for example the risk engine.
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    actor_role: Mapped[str] = mapped_column(String(32))
    entity_type: Mapped[str] = mapped_column(String(64))
    entity_id: Mapped[uuid.UUID]
    action: Mapped[str] = mapped_column(String(64))
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    reason: Mapped[str | None] = mapped_column(String(500))


class IdempotencyKey(RecordMixin, Base):
    __tablename__ = "idempotency_keys"
    __table_args__ = (UniqueConstraint("actor_id", "key"),)

    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))
    status_code: Mapped[int]
    response: Mapped[dict[str, Any]] = mapped_column(JSONB)


class TaskExplanation(RecordMixin, Base):
    """The guide to a template task, saved so that AI writes it only once.

    Built from template text alone, so it holds nothing about any person.
    """

    __tablename__ = "task_explanations"

    template_task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("template_tasks.id"), unique=True
    )
    source: Mapped[str] = mapped_column(String(32))
    guide: Mapped[dict[str, Any]] = mapped_column(JSONB)


class EndedSession(Base):
    """A sign-in that was signed out. Kept until it would have run out anyway."""

    __tablename__ = "ended_sessions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(index=True)


class RateLimit(Base):
    """One counter per hashed key, shared by every server process."""

    __tablename__ = "rate_limits"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    window_started_at: Mapped[datetime]
    count: Mapped[int]
