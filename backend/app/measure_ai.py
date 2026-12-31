"""Measure how often the AI's messages can be used. Every person and step here is invented.

python -m app.measure_ai            asks each configured AI for all sample messages
python -m app.measure_ai --limit 6  only the first six

It needs the AI keys from .env, sends nothing to anyone and saves nothing.
"""

import argparse
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.ai import escalation_writer, manager_assistant
from app.ai.client import Provider, configured_providers
from app.ai.escalation_writer import EscalationFacts
from app.ai.manager_assistant import SupportFacts, choose_support
from app.core.settings import get_settings
from app.models.enums import TaskParty
from app.schemas.assistant import Source

# Free plans allow only so many words a minute.
PAUSE_SECONDS = 5.0

_LATE: list[tuple[str, ...]] = [
    ("Team Plan",),
    ("Meet Your Buddy & Team Lunch",),
    ("Start Your First Project",),
    ("Soon-to-Launch Product Demo",),
    ("Join the Customer Call", "Weekly Team Update"),
    ("Laptop & Access Setup", "Security Training", "Read the Handbook"),
]


@dataclass
class Counted:
    """A provider that also remembers how often it was asked."""

    real: Provider
    name: Source
    asked: int = 0
    failed: int = 0

    def complete(self, system: str, prompt: str, schema: dict[str, Any]) -> str:
        self.asked += 1
        try:
            return self.real.complete(system, prompt, schema)
        except Exception:
            self.failed += 1
            raise


@dataclass
class Result:
    counts: Counter[str] = field(default_factory=Counter)
    seconds: list[float] = field(default_factory=list)


def _message(steps: tuple[str, ...], send_to: TaskParty) -> EscalationFacts:
    facts = [f"{s} was due on {3 + n:02d} May and is waiting on you." for n, s in enumerate(steps)]
    if not steps:
        facts = ["J1 has no late step. HR would like a short update on how J1 is doing."]
    return EscalationFacts(
        joiner_name="Asha Example",
        send_to=send_to,
        facts={f"F{n}": text for n, text in enumerate(facts, start=1)},
        reason="Late steps",
        message="Prepared by rules.",
        steps=steps,
    )


def _support(steps: tuple[str, ...], waits_on: TaskParty) -> SupportFacts:
    late = {waits_on: list(steps)} if steps else {}
    kind, plan, message = choose_support(late, [])
    return SupportFacts({}, kind, plan, message, steps)


Case = Callable[[list[Provider]], bool]


def cases() -> list[Case]:
    """24 messages: from HR to each kind of reader, and from a manager to a joiner."""

    def from_hr(known: EscalationFacts) -> Case:
        return lambda providers: not escalation_writer.write(known, providers).degraded

    def from_manager(known: SupportFacts) -> Case:
        return lambda providers: not manager_assistant.draft_support(known, providers).degraded

    readers = (TaskParty.JOINER, TaskParty.MANAGER, TaskParty.BUDDY)
    owners = (TaskParty.JOINER, TaskParty.IT, TaskParty.HR, TaskParty.BUDDY)
    hr = [from_hr(_message(steps, readers[n % 3])) for n, steps in enumerate(_LATE * 2)]
    hr += [from_hr(_message((), reader)) for reader in readers[1:]]
    manager = [from_manager(_support(s, owners[n % 4])) for n, s in enumerate(_LATE + _LATE[:3])]
    return [*hr, *manager, from_manager(_support((), TaskParty.JOINER))]


def measure(provider: Provider, todo: list[Case], pause: float = PAUSE_SECONDS) -> Result:
    result = Result()
    for case in todo:
        counted = Counted(provider, provider.name)
        started = time.perf_counter()
        usable = case([counted])
        result.seconds.append(time.perf_counter() - started)
        if usable:
            result.counts["first" if counted.asked == 1 + counted.failed else "corrected"] += 1
        else:
            result.counts["no answer" if counted.failed else "not usable"] += 1
        time.sleep(pause)
    return result


def report(name: str, result: Result) -> str:
    counts, total = result.counts, sum(result.counts.values())
    answered = total - counts["no answer"]
    usable = counts["first"] + counts["corrected"]
    typical = sorted(result.seconds)[total // 2]
    return (
        f"{name}: {usable} of {answered} answers usable "
        f"({counts['first']} at once, {counts['corrected']} after one correction). "
        f"Not usable: {counts['not usable']}. "
        f"No answer from the service: {counts['no answer']}. Typical time: {typical:.1f} s."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure how often AI messages can be used.")
    parser.add_argument("--limit", type=int, default=None)
    todo = cases()[: parser.parse_args().limit]
    settings = get_settings()
    with httpx.Client(timeout=settings.ai_timeout_seconds) as http:
        providers = configured_providers(settings, http)
        if not providers:
            raise SystemExit("No AI key is set, so there is nothing to measure.")
        for provider in providers:
            print(report(provider.name, measure(provider, todo)))


if __name__ == "__main__":
    main()
