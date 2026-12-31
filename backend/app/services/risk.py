"""Explainable readiness rules (architecture.md section 9.4). AI may explain, not decide."""

from collections.abc import Collection, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any
from zoneinfo import ZoneInfo

from app.models import PulseSurvey, TaskInstance
from app.models.enums import ReadinessBand, SurveyVisibility, TaskParty, TaskStatus
from app.services.progress import (
    asked_givers,
    completion_percent,
    expected_percent,
    is_overdue,
    waiting_on,
)

LINK_WAIT_LIMIT = timedelta(days=2)
DELAYED_GAP = 20
AT_RISK_BELOW = 75
VERY_LOW_PENALTY = 25


class SignalCode(StrEnum):
    COMPLIANCE_OVERDUE = "compliance_overdue"
    JOINER_OVERDUE = "joiner_overdue"
    OTHERS_OVERDUE = "others_overdue"
    PULSE_LOW = "pulse_low"
    REWORK = "rework"
    LINK_WAITING = "link_waiting"
    SUPPORT_SUGGESTED = "support_suggested"


# Could expose survey answers or coaching detail, so HR sees one general signal instead.
PRIVATE_SIGNALS = {SignalCode.PULSE_LOW, SignalCode.REWORK}


@dataclass(frozen=True)
class Signal:
    code: SignalCode
    penalty: int
    detail: str
    evidence_ids: tuple[str, ...] = ()

    def as_json(self) -> dict[str, Any]:
        return {**asdict(self), "evidence_ids": list(self.evidence_ids)}


@dataclass(frozen=True)
class Readiness:
    band: ReadinessBand
    score: int
    signals: tuple[Signal, ...]

    @property
    def needs_alert(self) -> bool:
        """A very low check-in or repeated rework matters even when the plan is on time.

        Both raise an alert, so HR cannot tell from the alert which of the two it was.
        """
        return self.band != ReadinessBand.ON_TRACK or any(
            s.code == SignalCode.REWORK
            or (s.code == SignalCode.PULSE_LOW and s.penalty == VERY_LOW_PENALTY)
            for s in self.signals
        )


@dataclass(frozen=True)
class HrSignal:
    code: SignalCode
    detail: str
    evidence_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class HrReadiness:
    """HR's view. There is no score, because it could be used to work out survey ratings."""

    band: ReadinessBand
    signals: tuple[HrSignal, ...]


def _ids(tasks: Sequence[TaskInstance]) -> tuple[str, ...]:
    return tuple(str(t.id) for t in tasks)


def assess(
    tasks: Sequence[TaskInstance], surveys: Sequence[PulseSurvey], now: datetime, timezone: str
) -> Readiness:
    """Only check-ins the joiner shared are used, so this never hints at any other answer.

    A check-in step that has not been sent is ignored as well. If it were not, its warning would
    disappear when a confidential answer arrives, and that would give it away.
    """
    today = now.astimezone(ZoneInfo(timezone)).date()
    # Always in the same order. Otherwise an alert would look changed when only the order is.
    tasks = sorted(
        (t for t in tasks if t.definition.survey_checkpoint is None),
        key=lambda t: (t.due_date, t.id),
    )
    surveys = [s for s in surveys if s.visibility == SurveyVisibility.SHARE_WITH_HR]
    overdue = [t for t in tasks if is_overdue(t, today)]
    compliance = [t for t in overdue if t.definition.is_compliance]
    ordinary = [t for t in overdue if not t.definition.is_compliance]
    joiner_side = [t for t in ordinary if waiting_on(t) == TaskParty.JOINER]
    other_side = [t for t in ordinary if waiting_on(t) != TaskParty.JOINER]
    reworked = [t for t in tasks if t.status != TaskStatus.COMPLETED and t.rework_count >= 2]
    link_waiting = [
        t
        for t in tasks
        if t.status != TaskStatus.COMPLETED
        and t.link_requested_at is not None
        and TaskParty.MANAGER in asked_givers(t)
        and now - t.link_requested_at > LINK_WAIT_LIMIT
    ]

    signals: list[Signal] = []

    def add(code: SignalCode, penalty: int, detail: str, evidence: tuple[str, ...]) -> None:
        signals.append(Signal(code, penalty, detail, evidence))

    if compliance:
        add(SignalCode.COMPLIANCE_OVERDUE, 25, "Mandatory training is overdue", _ids(compliance))
    if joiner_side:
        count = len(joiner_side)
        detail = f"Joiner tasks overdue: {count}"
        add(SignalCode.JOINER_OVERDUE, min(8 * count, 24), detail, _ids(joiner_side))
    if other_side:
        count = len(other_side)
        detail = f"Late tasks that do not wait on the joiner: {count}"
        add(SignalCode.OTHERS_OVERDUE, min(5 * count, 15), detail, _ids(other_side))
    if surveys:
        latest = max(surveys, key=lambda s: s.checkpoint_day)
        if latest.rating <= 3:
            penalty = VERY_LOW_PENALTY if latest.rating <= 2 else 10
            detail = f"Day {latest.checkpoint_day} check-in rated {latest.rating}/5"
            add(SignalCode.PULSE_LOW, penalty, detail, (str(latest.id),))
    if reworked:
        add(SignalCode.REWORK, 10, "Work sent back more than once", _ids(reworked))
    if link_waiting:
        add(SignalCode.LINK_WAITING, 5, "A link request is unanswered", _ids(link_waiting))

    score = max(0, 100 - sum(s.penalty for s in signals))
    if expected_percent(tasks, today) - completion_percent(tasks) >= DELAYED_GAP:
        band = ReadinessBand.DELAYED
    elif score < AT_RISK_BELOW or compliance:
        band = ReadinessBand.AT_RISK
    else:
        band = ReadinessBand.ON_TRACK
    return Readiness(band, score, tuple(signals))


def known_to_hr(
    band: ReadinessBand, signals: Sequence[dict[str, Any]], shared: Collection[str]
) -> bool:
    """Whether an alert would exist without check-ins that HR may not read.

    Alerts no longer use those, but resolved ones from before still may. Seeing such an alert
    would tell HR that a private answer was low.
    """
    left = [
        s
        for s in signals
        if s["code"] != SignalCode.PULSE_LOW or set(s["evidence_ids"]) <= set(shared)
    ]
    if len(left) == len(signals) or band == ReadinessBand.DELAYED:
        return True
    codes = {s["code"] for s in left}
    score = 100 - sum(s["penalty"] for s in left)
    return score < AT_RISK_BELOW or bool(codes & {SignalCode.COMPLIANCE_OVERDUE, SignalCode.REWORK})


def for_hr(readiness: Readiness) -> HrReadiness:
    """Remove the score and anything that points to a survey answer or coaching detail."""
    signals = [
        HrSignal(s.code, s.detail, s.evidence_ids)
        for s in readiness.signals
        if s.code not in PRIVATE_SIGNALS
    ]
    if len(signals) < len(readiness.signals):
        signals.append(HrSignal(SignalCode.SUPPORT_SUGGESTED, "A manager check-in may help"))
    return HrReadiness(readiness.band, tuple(signals))
