from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.settings import Settings
from app.models import OnboardingAssignment
from app.services.alerts import sync_alert
from app.services.risk import Readiness, assess


def refresh_readiness(
    session: Session, assignment: OnboardingAssignment, settings: Settings
) -> Readiness:
    """Recalculate a joiner's readiness and update their alert, in the caller's transaction."""
    now = datetime.now(UTC)
    readiness = assess(assignment.tasks, assignment.surveys, now, settings.app_timezone)
    sync_alert(session, assignment, readiness, now)
    return readiness
