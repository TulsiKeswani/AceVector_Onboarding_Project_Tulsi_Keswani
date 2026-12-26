"""Writes HR's one-minute brief for today.

Rules choose and rank the facts in services/today.py. AI decides what matters most among them and
says it plainly. If it cannot, or if it strays from the facts, rules write the brief instead.
"""

import hashlib
import re
from collections import OrderedDict
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict

from app.ai.client import Label, Provider, generate
from app.ai.hr_assistant import HrFacts, supported_by
from app.ai.joiner_assistant import redact
from app.schemas.hr import BriefOut, HrCitationOut, NeedOut, TodayOut
from app.services.today import days

MAX_POINTS = 3
_SHOWN = 6
_KEPT = 50
_TO_DO = "HR TO DO: "
_DEADLINE = re.compile(r"\bwithin\b", re.IGNORECASE)

SYSTEM = """You brief a senior HR leader who has one minute to learn what matters today.
Use only the FACTS. Never add a fact, number, cause, effect, deadline, person or advice that is not
in them. "3 days late" means the date passed 3 days ago, never that 3 days remain.
People appear only as labels: J1 is a joiner and M1 is a manager. Write the label, never a name.
People are "they", never "he" or "she". Never blame, rank or compare people.
Write calm, complete sentences, the way a trusted colleague speaks. No orders, no markdown, and no
F labels or "HR TO DO" inside a sentence.

"headline": at most 18 words, about the first fact marked HR TO DO. If no fact is marked so, say
what most needs watching.
"points": two or three sentences, at most 25 words each. Choose what matters most next: missing
mandatory training and how late it is, missed sessions, who a late step waits on, and what else HR
has to do today. Leave out what is going well or is minor.

Write each sentence from exactly one fact, and give that fact's F label in "fact". Use each fact
only once, so nothing is said twice."""


class Sentence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    fact: Label


class BriefDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    headline: Sentence
    points: list[Sentence]


@dataclass
class BriefCache:
    """The same facts always give the same brief, so the AI is asked once for each set."""

    items: OrderedDict[str, BriefOut] = field(default_factory=OrderedDict)

    def get(self, version: str) -> BriefOut | None:
        return self.items.get(version)

    def keep(self, version: str, brief: BriefOut) -> None:
        self.items[version] = brief
        while len(self.items) > _KEPT:
            self.items.popitem(last=False)


def _people(number: int) -> str:
    return f"{number} joiner" if number == 1 else f"{number} joiners"


def _training(today: TodayOut) -> list[str]:
    return [
        f"{s.joiner_name} has not finished mandatory training: {', '.join(s.training)}, "
        f"{days(s.training_days_late)} late."
        for s in today.stuck
        if s.training
    ]


def _sessions(today: TodayOut) -> list[str]:
    return [
        f"{s.joiner_name} has missed time with their manager or buddy: {', '.join(s.sessions)}."
        for s in today.stuck
        if s.sessions
    ]


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def _need(need: NeedOut) -> str:
    """One full sentence, so nobody can misread who must do what."""
    name, title, detail = need.joiner_name, _lower_first(need.title), need.detail.rstrip(".")
    match need.kind:
        case "check_in":
            # What someone answered is never sent to the AI, and neither is who it was.
            return "HR needs to follow up on a check-in that a joiner shared with HR."
        case "approval":
            return f"HR needs to {title} about {name}. Reason: {_lower_first(detail)}."
        case "sign_up":
            return f"{name}'s {title}, so they cannot sign in. {detail.split('. ')[0]}."
        case "step":
            return f"{name} still needs {need.title}. {detail}."
        case "buddy":
            return f"{name} has {title}. {detail}."


def _facts(today: TodayOut) -> list[str]:
    """Most important first. Confidential items are left out: only the page shows them."""
    f = today.figures
    facts = [
        f"Today is {today.day:%A} {today.day.day} {today.day:%B}. {_people(f.joiners)} in "
        f"onboarding: {f.on_track} on track, {f.at_risk} at risk, {f.delayed} delayed. "
        f"Late steps: {f.late_steps}. Steps finished today: {f.finished_today}."
    ]
    facts += [f"{_TO_DO}{_need(n)}" for n in today.needs if not n.confidential][:_SHOWN]
    facts += _training(today)[:_SHOWN] or ["No mandatory training is late."]
    facts += _sessions(today)[:_SHOWN]
    facts += [
        f"{s.joiner_name} has {s.late_steps} late steps, the oldest {days(s.days_late)} late, "
        f"waiting on {', '.join(s.waiting_on)}."
        for s in today.stuck[:MAX_POINTS]
    ]
    for item in today.coming_up[:_SHOWN]:
        when = (
            "today" if item.day == today.day else f"on {item.day:%A} {item.day.day} {item.day:%B}"
        )
        facts.append(f"Coming up {when}: {item.joiner_name}, {item.title} ({item.detail}).")
    return facts


def gather_today(today: TodayOut, known: HrFacts) -> HrFacts:
    """Today's facts, with people hidden behind labels."""
    lines = [redact(text, known.private_names) for text in _facts(today)]
    return replace(known, facts={f"F{n}": text for n, text in enumerate(lines, start=1)})


def _prompt(known: HrFacts) -> str:
    return "FACTS\n" + "\n".join(f"{label}: {text}" for label, text in known.facts.items())


def version_of(known: HrFacts) -> str:
    """Changes whenever a fact or a person behind it changes."""
    people = [f"{c.assignment_id} {c.text}" for c in known.joiners.values()]
    text = "\n".join([_prompt(known), *people, *known.managers.values()])
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def brief_by_rules(today: TodayOut) -> BriefOut:
    """Complete on its own, so the page never waits for the AI."""
    f = today.figures
    needs = today.needs
    if not f.joiners:
        headline, points = "Nobody is being onboarded right now.", []
    else:
        if needs:
            many = "1 thing needs" if len(needs) == 1 else f"{len(needs)} things need"
            headline = f"{many} you today, starting with {needs[0].joiner_name}."
        elif today.stuck:
            headline = f"Nothing needs you, but {_people(len(today.stuck))} have late steps."
        else:
            headline = "Everyone is on track and nothing needs you today."
        points = [*_training(today)[:1], *_sessions(today)[:1]]
        points += [
            f"{s.joiner_name} needs the most help: {s.late_steps} steps late, "
            f"up to {days(s.days_late)}, "
            f"waiting on {', '.join(s.waiting_on)}."
            for s in today.stuck[:1]
        ]
        joining = [c for c in today.coming_up if c.kind == "joins" and not c.ready]
        points += [
            f"{c.joiner_name} joins {'today' if c.day == today.day else 'this week'} "
            f"and is not ready: {c.detail}."
            for c in joining[:1]
        ]
    return BriefOut(
        headline=headline,
        points=points[:MAX_POINTS],
        citations=[],
        source="fallback",
        degraded=True,
        generated_at=datetime.now(UTC),
    )


def _is_valid(draft: BriefDraft, known: HrFacts) -> bool:
    parts = [draft.headline, *draft.points]
    used = [part.fact for part in parts]
    return (
        1 <= len(draft.points) <= MAX_POINTS
        and len(used) == len(set(used))
        and set(used) <= known.facts.keys()
        and all(
            part.text.strip()
            and len(part.text) <= 240
            and not _DEADLINE.search(part.text)
            and supported_by(part.text, known.facts[part.fact])
            for part in parts
        )
    )


def write_brief(
    known: HrFacts, today: TodayOut, providers: list[Provider], cache: BriefCache
) -> BriefOut:
    if not known.joiners:
        return brief_by_rules(today)
    result = generate(
        providers, SYSTEM, _prompt(known), BriefDraft, lambda draft: _is_valid(draft, known), {}
    )
    if result is None:
        return brief_by_rules(today)
    draft, source = result
    brief = BriefOut(
        headline=known.with_names(draft.headline.text),
        points=[known.with_names(point.text) for point in draft.points],
        citations=[
            HrCitationOut(text=known.cite(part.fact).text.removeprefix(_TO_DO), assignment_id=None)
            for part in (draft.headline, *draft.points)
        ],
        source=source,
        degraded=False,
        generated_at=datetime.now(UTC),
    )
    cache.keep(version_of(known), brief)
    return brief
