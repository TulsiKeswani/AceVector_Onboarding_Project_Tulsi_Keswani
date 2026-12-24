from enum import StrEnum


class UserRole(StrEnum):
    EMPLOYEE = "employee"
    MANAGER = "manager"
    HR = "hr"


class Phase(StrEnum):
    PRE_JOINING = "pre_joining"
    ONBOARDING = "onboarding"
    POST_ONBOARDING = "post_onboarding"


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


class AlertStatus(StrEnum):
    OPEN = "open"
    SUPPORT_SENT = "support_sent"
    RESOLVED = "resolved"
