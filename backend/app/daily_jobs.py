"""What the app does by itself once a day: deletes old papers and sends the reminder emails.

It runs inside the app, so it needs no other service. When the app sleeps, as on a free plan, the
work is done when it next wakes up that day.
"""

import logging
import threading
from collections.abc import Callable
from datetime import date, datetime
from zoneinfo import ZoneInfo

import httpx

from app.core.database import session_factory
from app.core.settings import Settings
from app.email.client import Mailer
from app.services import papers, reminders
from app.storage.client import Storage

logger = logging.getLogger("app.daily")

FROM_HOUR = 9
CHECK_EVERY_SECONDS = 600
START_AFTER_SECONDS = 30
TRIES_A_DAY = 3


def do_todays_work(settings: Settings) -> None:
    with session_factory()() as session:
        with httpx.Client(timeout=settings.storage_timeout_seconds) as http:
            deleted = papers.delete_due(session, Storage(http, settings), settings)
        with httpx.Client(timeout=settings.email_timeout_seconds) as http:
            sent = reminders.send_all(session, Mailer(http, settings), settings)
    logger.info("Daily work done: %s papers deleted, %s emails sent", deleted, sent)


class DailyJobs:
    """Looks at the clock now and then. The database is asked once a day, so it can rest."""

    def __init__(self, settings: Settings, work: Callable[[Settings], None] = do_todays_work):
        self._settings, self._work = settings, work
        self._stop = threading.Event()
        self._day: date | None = None
        self._tries = 0

    def start(self) -> None:
        threading.Thread(target=self._run, name="daily-jobs", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        pause = START_AFTER_SECONDS
        while not self._stop.wait(pause):
            self.check(datetime.now(ZoneInfo(self._settings.app_timezone)))
            pause = CHECK_EVERY_SECONDS

    def check(self, now: datetime) -> None:
        if now.hour < FROM_HOUR:
            return
        if self._day != now.date():
            self._day, self._tries = now.date(), 0
        if self._tries >= TRIES_A_DAY:
            return
        self._tries += 1
        try:
            self._work(self._settings)
        except Exception as exc:  # A problem here must never stop the app.
            logger.error("Daily work stopped: %s", type(exc).__name__)
        else:
            self._tries = TRIES_A_DAY
