"""Keeps one active risk alert per joiner in step with the current signals."""

import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import OnboardingAssignment, RiskAlert
from app.models.enums import AlertStatus
from app.services import audit
from app.services.risk import Readiness

QUIET_PERIOD = timedelta(days=7)


def sync_alerts(
    session: Session, found: Sequence[tuple[OnboardingAssignment, Readiness]], now: datetime
) -> list[RiskAlert]:
    """Create or refresh the alerts, in a fixed number of queries. Only a person resolves one."""
    if not found:
        return []
    ids = sorted(assignment.id for assignment, _ in found)
    # Locking the assignments, always in the same order, stops two requests from each creating one.
    session.execute(
        select(OnboardingAssignment.id)
        .where(OnboardingAssignment.id.in_(ids))
        .order_by(OnboardingAssignment.id)
        .with_for_update()
    )
    alerts = select(RiskAlert).where(RiskAlert.assignment_id.in_(ids))
    active = {
        a.assignment_id: a
        for a in session.scalars(alerts.where(RiskAlert.status != AlertStatus.RESOLVED))
    }
    recent = alerts.where(RiskAlert.resolved_at > now - QUIET_PERIOD)
    # The latest one wins, as it is read last.
    previous: dict[uuid.UUID, RiskAlert] = {
        a.assignment_id: a for a in session.scalars(recent.order_by(RiskAlert.resolved_at))
    }

    kept, new = [], []
    for assignment, readiness in found:
        signals = [s.as_json() for s in readiness.signals]
        alert = active.get(assignment.id)
        if alert is not None:
            alert.band, alert.signals = readiness.band, signals
            kept.append(alert)
            continue
        if not readiness.needs_alert:
            continue
        last = previous.get(assignment.id)
        if last is not None and {s["code"] for s in signals} <= {s["code"] for s in last.signals}:
            continue  # Someone has just dealt with exactly this.
        new.append(RiskAlert(assignment_id=assignment.id, band=readiness.band, signals=signals))
    session.add_all(new)
    session.flush()
    for alert in new:
        after = {"band": alert.band.value}
        audit.record(session, None, "risk_alert", alert.id, "open", after=after)
    return kept + new


def sync_alert(
    session: Session, assignment: OnboardingAssignment, readiness: Readiness, now: datetime
) -> RiskAlert | None:
    return next(iter(sync_alerts(session, [(assignment, readiness)], now)), None)
