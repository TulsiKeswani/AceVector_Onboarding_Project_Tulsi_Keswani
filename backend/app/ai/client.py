"""Calls Groq, then Gemini, until one gives a usable answer."""

import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, Protocol

import httpx
from pydantic import BaseModel, BeforeValidator, ValidationError

from app.core.settings import Settings
from app.schemas.assistant import Source

logger = logging.getLogger("app.ai")

MAX_OUTPUT_TOKENS = 1200
RETRY_DELAY_SECONDS = 0.4


def _label_only(value: object) -> object:
    """Models sometimes return "T3: the whole line" when asked for the label T3."""
    found = re.match(r"\W*([A-Z]\d{1,3})\b", value) if isinstance(value, str) else None
    return found[1] if found else value


Label = Annotated[str, BeforeValidator(_label_only)]


class Provider(Protocol):
    @property
    def name(self) -> Source: ...

    def complete(self, system: str, prompt: str, schema: dict[str, Any]) -> str: ...


@dataclass(frozen=True)
class GroqProvider:
    http: httpx.Client
    base_url: str
    api_key: str
    model: str
    name: Source = "groq"

    def complete(self, system: str, prompt: str, schema: dict[str, Any]) -> str:
        response = self.http.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                "reasoning_effort": "low",
                "max_completion_tokens": MAX_OUTPUT_TOKENS,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "answer", "strict": True, "schema": schema},
                },
            },
        )
        response.raise_for_status()
        choice = response.json()["choices"][0]
        if choice.get("finish_reason") == "length":
            raise ValueError("The answer was cut off.")
        return str(choice["message"]["content"])


@dataclass(frozen=True)
class GeminiProvider:
    http: httpx.Client
    base_url: str
    api_key: str
    model: str
    name: Source = "gemini"

    def complete(self, system: str, prompt: str, schema: dict[str, Any]) -> str:
        response = self.http.post(
            f"{self.base_url}/interactions",
            headers={"x-goog-api-key": self.api_key, "Api-Revision": "2026-05-20"},
            json={
                "model": self.model,
                "system_instruction": system,
                "input": prompt,
                "store": False,  # Gemini keeps conversations by default.
                "generation_config": {"max_output_tokens": MAX_OUTPUT_TOKENS},
                "response_format": {
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": schema,
                },
            },
        )
        response.raise_for_status()
        outputs = [s for s in response.json()["steps"] if s["type"] == "model_output"]
        return "".join(part["text"] for part in outputs[-1]["content"] if part["type"] == "text")


def configured_providers(settings: Settings, http: httpx.Client) -> list[Provider]:
    providers: list[Provider] = []
    if settings.groq_api_key:
        key = settings.groq_api_key.get_secret_value()
        providers.append(GroqProvider(http, settings.groq_base_url, key, settings.groq_model))
    if settings.gemini_api_key:
        key = settings.gemini_api_key.get_secret_value()
        providers.append(GeminiProvider(http, settings.gemini_base_url, key, settings.gemini_model))
    return providers


def _is_temporary(exc: Exception) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        # Groq answers 400 with this code when its model ignored the JSON format once.
        return exc.response.status_code >= 500 or "json_validate_failed" in exc.response.text
    # A timeout has already used up the wait, so move on instead of retrying.
    return isinstance(exc, httpx.TransportError) and not isinstance(exc, httpx.TimeoutException)


def generate[T: BaseModel](
    providers: list[Provider],
    system: str,
    prompt: str,
    shape: type[T],
    is_valid: Callable[[T], bool],
    labels: dict[str, list[str]],
    gives_up: Callable[[T], bool] = lambda draft: False,
    to_fix: Callable[[T], str] | None = None,
) -> tuple[T, Source] | None:
    """First answer that matches the shape and passes the caller's checks, with its source.

    `labels` names the list fields that may only hold certain values, and those values.
    When a model gives up, the next one is asked. If all others fail too, that draft is returned.
    `to_fix` says in words what is wrong with a draft, and the same model then rewrites it once.
    """
    schema = shape.model_json_schema()
    for name, allowed in labels.items():
        if allowed:
            schema["properties"][name]["items"] = {"type": "string", "enum": allowed}
    system += f"\nReply only with a JSON object with the keys: {', '.join(shape.model_fields)}."
    gave_up: tuple[T, Source] | None = None
    for provider in providers:
        asked, rewritten, failed = prompt, False, False
        while True:
            try:
                draft = shape.model_validate_json(provider.complete(system, asked, schema))
                if is_valid(draft):
                    return draft, provider.name
                if gives_up(draft):
                    logger.warning("%s: said it cannot answer", provider.name)
                    gave_up = draft, provider.name
                    break
                logger.warning("%s: answer failed the grounding checks", provider.name)
                if to_fix is None or rewritten:
                    break
                rewritten = True
                asked = (
                    f"{prompt}\n\nYOUR LAST DRAFT\n{draft.model_dump_json()}\n\n"
                    f"Write it again and correct this: {to_fix(draft)}"
                )
            except ValidationError:
                logger.warning("%s: answer had the wrong shape", provider.name)
                break
            except (httpx.HTTPError, httpx.InvalidURL, LookupError, TypeError, ValueError) as exc:
                # Log the kind of problem only. The message could contain the question.
                status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else ""
                logger.warning("%s: %s %s", provider.name, type(exc).__name__, status)
                if failed or not _is_temporary(exc):
                    break
                failed = True
                time.sleep(RETRY_DELAY_SECONDS)
    return gave_up
