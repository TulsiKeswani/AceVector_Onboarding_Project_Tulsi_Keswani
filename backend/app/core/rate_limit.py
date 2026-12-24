import hashlib
from datetime import timedelta

from sqlalchemy import case, func
from sqlalchemy.dialects.postgresql import insert

from app.core.database import get_engine
from app.core.errors import RateLimitedError
from app.models import RateLimit


def check_rate(scope: str, subject: str, limit: int, window: timedelta) -> None:
    """Count one attempt and refuse it when over the limit.

    Uses its own transaction, so failed requests still count.
    """
    key = hashlib.sha256(f"{scope}:{subject}".encode()).hexdigest()
    expired = RateLimit.window_started_at < func.now() - window
    query = (
        insert(RateLimit)
        .values(key=key, window_started_at=func.now(), count=1)
        .on_conflict_do_update(
            index_elements=[RateLimit.key],
            set_={
                "count": case((expired, 1), else_=RateLimit.count + 1),
                "window_started_at": case((expired, func.now()), else_=RateLimit.window_started_at),
            },
        )
        .returning(RateLimit.count)
    )
    with get_engine().begin() as connection:
        count = connection.execute(query).scalar_one()
    if count > limit:
        seconds = int(window.total_seconds())
        raise RateLimitedError("Too many attempts. Please wait a while and try again.", seconds)
