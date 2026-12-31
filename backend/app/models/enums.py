from enum import StrEnum


class UserRole(StrEnum):
    EMPLOYEE = "employee"
    MANAGER = "manager"
    HR = "hr"


class Phase(StrEnum):
    PRE_JOINING = "pre_joining"
    ONBOARDING = "onboarding"
    POST_ONBOARDING = "post_onboarding"


class SharedKind(StrEnum):
    LINK = "link"
    FILE = "file"


class ReviewRating(StrEnum):
    """A manager's own opinion after the 90 days. Never worked out from the figures."""

    VERY_GOOD = "very_good"
    GOOD = "good"
    NEEDS_IMPROVEMENT = "needs_improvement"


class TaskParty(StrEnum):
    JOINER = "joiner"
    MANAGER = "manager"
    BUDDY = "buddy"
    HR = "hr"
    IT = "it"


class TaskStatus(StrEnum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    SUBMITTED = "submitted"
    COMPLETED = "completed"


class AssignmentStatus(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    # HR took them out of onboarding. Kept on record, and nobody has access any more.
    REMOVED = "removed"


class ResourceKind(StrEnum):
    POLICY = "policy"
    DOCUMENT = "document"
    LEARNING = "learning"


class InterventionType(StrEnum):
    ONE_ON_ONE = "one_on_one"
    RESOURCE = "resource"
    BUDDY_PAIRING = "buddy_pairing"
    ESCALATION = "escalation"


class InterventionStatus(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    COMPLETED = "completed"


class CallStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    RESCHEDULED = "rescheduled"
    DECLINED = "declined"


class HrCallStatus(StrEnum):
    PLANNED = "planned"
    DONE = "done"
    CANCELLED = "cancelled"


class BlockerTag(StrEnum):
    NONE = "none"
    ACCESS_DELAY = "access_delay"
    UNCLEAR_EXPECTATIONS = "unclear_expectations"
    WORKLOAD = "workload"
    MISSING_SUPPORT = "missing_support"


class ReadinessBand(StrEnum):
    ON_TRACK = "on_track"
    AT_RISK = "at_risk"
    DELAYED = "delayed"


class DelayCause(StrEnum):
    """What holds up a late step. Worked out from its record, never stored."""

    NO_TIME = "no_time"
    NOT_CONFIRMED = "not_confirmed"
    SESSION_AHEAD = "session_ahead"
    NOT_CHECKED = "not_checked"
    NOT_GIVEN = "not_given"
    NO_BUDDY = "no_buddy"
    CANNOT_SIGN_IN = "cannot_sign_in"
    SENT_BACK = "sent_back"
    STARTED = "started"
    NOT_STARTED = "not_started"


class AlertStatus(StrEnum):
    OPEN = "open"
    SUPPORT_SENT = "support_sent"
    RESOLVED = "resolved"


class SurveyVisibility(StrEnum):
    """Who may read one check-in answer, chosen by the joiner. Averages always include it."""

    # Nobody. It can no longer be chosen, and answers sent this way stay closed.
    PRIVATE = "private"
    # HR reads the comment among others, without a name. The manager sees only group results.
    ANONYMOUS = "anonymous"
    SHARE_WITH_HR = "share_with_hr"  # The manager and HR.
    HR_CONFIDENTIAL = "hr_confidential_skip_manager"  # HR only. The manager is told nothing.


class InviteStatus(StrEnum):
    NOT_SENT = "not_sent"
    SENT = "sent"
    FAILED = "failed"


class EscalationKind(StrEnum):
    COMPLIANCE_OVERDUE = "compliance_overdue"
    WORK_OVERDUE = "work_overdue"
    LOW_CHECK_IN = "low_check_in"
    RAISED_BY_HR = "raised_by_hr"
    JOINER_MESSAGE = "joiner_message"
    NO_BUDDY = "no_buddy"
    ALERT_UNANSWERED = "alert_unanswered"


class TemplateStatus(StrEnum):
    """Who has a role's plan now. Only a published one can be given to a joiner."""

    DRAFT = "draft"
    WITH_MANAGER = "with_manager"
    RETURNED = "returned"
    # The manager could not write it, so HR has to choose again.
    DECLINED = "declined"
    PUBLISHED = "published"


class EscalationStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"
