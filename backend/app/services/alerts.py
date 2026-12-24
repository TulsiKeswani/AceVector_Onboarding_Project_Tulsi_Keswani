"""Keeps one active risk alert per joiner in step with the current signals."""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import OnboardingAssignment, RiskAlert
from app.models.enums import AlertStatus, ReadinessBand
from app.services import audit
from app.services.risk import Readiness

QUIET_PERIOD = timedelta(days=7)


def sync_alert(
    session: Session, assignment: OnboardingAssignment, readiness: Readiness, now: datetime
) -> RiskAlert | None:
    """Create or refresh the alert. Only a person resolves one."""
    # Locking the assignment stops two requests from each creating an alert.
    session.execute(
        select(OnboardingAssignment.id)
        .where(OnboardingAssignment.id == assignment.id)
        .with_for_update()
    )
    alerts = select(RiskAlert).where(RiskAlert.assignment_id == assignment.id)
    signals = [s.as_json() for s in readiness.signals]

    active = session.scalar(alerts.where(RiskAlert.status != AlertStatus.RESOLVED))
    if active is not None:
        active.band, active.signals = readiness.band, signals
        session.flush()
        return active
    if readiness.band == ReadinessBand.ON_TRACK:
        return None

    previous = session.scalar(
        alerts.where(RiskAlert.resolved_at > now - QUIET_PERIOD)
        .order_by(RiskAlert.resolved_at.desc())
        .limit(1)
    )
    if previous is not None:
        already_handled = {s["code"] for s in previous.signals}
        if {s["code"] for s in signals} <= already_handled:
            return None

    alert = RiskAlert(assignment_id=assignment.id, band=readiness.band, signals=signals)
    session.add(alert)
    session.flush()
    audit.record(session, None, "risk_alert", alert.id, "open", after={"band": alert.band.value})
    return alert
