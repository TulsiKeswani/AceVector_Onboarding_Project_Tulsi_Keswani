"""Keeps HR's lists for as long as nothing has changed, so a big company does not wait for them.

Working out the same page again for 1,000 joiners takes seconds. Every change in this app adds a row
to `audit_logs` or `idempotency_keys`, so counting those rows tells whether a kept page is still
right. Pages are kept per person, because nobody sees their own onboarding as HR.
"""

import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, NamedTuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.settings import Settings
from app.models import AuditLog, IdempotencyKey

# Some things change with time alone, such as a session that has now been held.
FRESH_FOR_SECONDS = 600
# In a big company someone changes something every few seconds. There, other people's changes may
# take this long to show. Smaller companies, and one's own changes, always show at once.
BIG_COMPANY, SHORT_WAIT_SECONDS = 300, 30
MOST_PAGES = 100


class Version(NamedTuple):
    day: str
    everyone: tuple[int, int]
    mine: tuple[int, int]


def version_of(session: Session, actor: Actor, settings: Settings) -> Version:
    changes = select(
        select(func.count()).select_from(AuditLog).scalar_subquery(),
        select(func.count()).select_from(IdempotencyKey).scalar_subquery(),
        select(func.count()).where(AuditLog.actor_id == actor.id).scalar_subquery(),
        select(func.count()).where(IdempotencyKey.actor_id == actor.id).scalar_subquery(),
    )
    a, b, c, d = session.execute(changes).one()
    return Version(settings.today().isoformat(), (a, b), (c, d))


@dataclass
class _Page:
    lock: threading.Lock = field(default_factory=threading.Lock)
    version: Version | None = None
    kept_at: float = 0.0
    joiners: int = 0
    value: Any = None

    def is_right(self, now: Version) -> bool:
        if self.version is None:
            return False
        age = time.monotonic() - self.kept_at
        if self.version == now:
            return age < FRESH_FOR_SECONDS
        same_for_me = (self.version.day, self.version.mine) == (now.day, now.mine)
        return same_for_me and self.joiners >= BIG_COMPANY and age < SHORT_WAIT_SECONDS


class KeptPages:
    """Lives in this server's memory only. A second server simply keeps its own."""

    def __init__(self, *, on: bool = True) -> None:
        self._on = on
        self._lock = threading.Lock()
        self._pages: OrderedDict[tuple[str, str], _Page] = OrderedDict()

    def _page(self, key: tuple[str, str]) -> _Page:
        with self._lock:
            page = self._pages.setdefault(key, _Page())
            self._pages.move_to_end(key)
            while len(self._pages) > MOST_PAGES:
                self._pages.popitem(last=False)
            return page

    def get[T](
        self,
        name: str,
        session: Session,
        actor: Actor,
        settings: Settings,
        build: Callable[[], tuple[T, int]],
    ) -> T:
        """`build` gives the page and the number of joiners in it. Nobody may change the page."""
        if not self._on:
            return build()[0]
        page = self._page((name, str(actor.id)))
        # Several requests for the same page wait for one answer instead of all working it out.
        with page.lock:
            # Read before building: a change made meanwhile then counts as new the next time.
            now = version_of(session, actor, settings)
            if not page.is_right(now):
                value, joiners = build()
                page.value, page.joiners = value, joiners
                page.version, page.kept_at = now, time.monotonic()
            found: T = page.value
            return found
