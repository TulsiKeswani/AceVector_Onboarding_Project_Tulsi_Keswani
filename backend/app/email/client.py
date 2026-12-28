"""Sends email through Brevo's web API. Never raises: the caller always learns what happened."""

import logging
import time
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import httpx

from app.core.settings import Settings

logger = logging.getLogger("app.email")

RETRY_DELAY_SECONDS = 0.4


class EmailResult(StrEnum):
    SENT = "sent"
    NOT_SET_UP = "not_set_up"
    NOT_ALLOWED = "not_allowed"
    TIMED_OUT = "timed_out"
    BUSY = "busy"
    REFUSED = "refused"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class Email:
    to_address: str
    to_name: str
    subject: str
    html: str
    text: str


@dataclass(frozen=True)
class Mailer:
    http: httpx.Client
    settings: Settings

    def send(self, email: Email, *, with_password: bool) -> EmailResult:
        """`with_password` says whether the sender proved who they are."""
        settings = self.settings
        if settings.brevo_api_key is None:
            return EmailResult.NOT_SET_UP
        if not settings.may_email(email.to_address, with_password=with_password):
            return EmailResult.NOT_ALLOWED
        request: dict[str, Any] = {
            "url": f"{settings.brevo_base_url}/smtp/email",
            "headers": {
                "api-key": settings.brevo_api_key.get_secret_value(),
                "accept": "application/json",
            },
            "json": {
                "sender": {"email": settings.email_from, "name": settings.email_from_name},
                "to": [{"email": email.to_address, "name": email.to_name}],
                "subject": email.subject,
                "htmlContent": email.html,
                "textContent": email.text,
            },
        }
        result = self._post(request)
        if result == EmailResult.UNAVAILABLE:
            time.sleep(RETRY_DELAY_SECONDS)
            result = self._post(request)
        return result

    def _post(self, request: dict[str, Any]) -> EmailResult:
        # Log the kind of problem only. The details could hold the address or the secret link.
        try:
            response = self.http.post(**request)
        except httpx.TimeoutException:
            # It may have been sent already, so a second try could send it twice.
            logger.warning("brevo: timed out")
            return EmailResult.TIMED_OUT
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            logger.warning("brevo: %s", type(exc).__name__)
            return EmailResult.UNAVAILABLE
        if response.is_success:
            return EmailResult.SENT
        logger.warning("brevo: answered %s", response.status_code)
        if response.status_code == 429:
            return EmailResult.BUSY
        if response.status_code >= 500:
            return EmailResult.UNAVAILABLE
        return EmailResult.REFUSED
