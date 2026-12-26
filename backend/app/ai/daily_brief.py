"""Writes HR's one-minute brief for today.

Rules choose and rank the facts in services/today.py. AI decides what matters most among them and
says it plainly. If it cannot, or if it strays from the facts, rules write the brief instead.
"""

import hashlib
import re
import uuid
from collections import OrderedDict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict

from app.ai.client import Label, Provider, generate
from app.ai.hr_assistant import HrFacts, supported_by
from app.ai.joiner_assistant import redact
from app.schemas.hr import BriefOut, HrCitationOut, HrJoinerOut, NeedOut, StuckOut, TodayOut
from app.services.today import days

MAX_POINTS = 3
_SHOWN = 6
_KEPT = 50
_TO_DO = "HR TO DO: "
_TRAINING_LATE = "has not finished mandatory training"
_TRAINING_TOTAL = "joiners are late on mandatory training"
_DEADLINE = re.compile(r"\bwithin\b", re.IGNORECASE)

SYSTEM = """You brief a senior HR leader who has one minute to learn what matters today.
Use only the FACTS. Never add a fact, number, cause, effect, deadline, person or advice that is not
in them. "3 days late" means the date passed 3 days ago, never that 3 days remain.
People appear only as labels: J1 is a joiner and M1 is a manager. Write the label, never a name.
People are "they", never "he" or "she". Never blame, rank or compare people.
Write calm, complete sentences, the way a trusted colleague speaks. No orders, no markdown, and no
F labels or "HR TO DO" inside a sentence.

"headline": at most 18 words, written from the fact named under HEADLINE.
"points": three sentences, at most 25 words each. One is written from a fact named under MUST
INCLUDE, if there are any. Choose what matters most next: missing
mandatory training and how late it is, missed sessions, who a late step waits on, and what else HR
has to do today. Leave out what is going well or is minor.
When a fact gives a total for several joiners, use it instead of naming one of them.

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
        f"{s.joiner_name} {_TRAINING_LATE}: {', '.join(s.training)}, "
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


def _late(today: TodayOut) -> list[StuckOut]:
    return [s for s in today.stuck if s.late_steps]


def _training_total(today: TodayOut) -> list[str]:
    """For when there are too many people to name."""
    found = [s.training_days_late for s in today.stuck if s.training]
    if len(found) < 2:
        return []
    return [f"{len(found)} {_TRAINING_TOTAL}, up to {days(max(found))}."]


def _sessions_total(today: TodayOut) -> list[str]:
    number = sum(bool(s.sessions) for s in today.stuck)
    if number < 2:
        return []
    return [f"{number} joiners have missed time with their manager or buddy."]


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
            return f"{name} cannot sign in. {need.title}. {detail.split('. ')[0]}."
        case "step":
            return f"{name} still needs {need.title}. {detail}."
        case "follow_up":
            # The reason could be a check-in, so it is left out.
            return f"HR sent a {title.split(' has ')[0]} about {name} and has no result yet."
        case "reminder":
            return f"HR needs to {title} for {name}. {detail}."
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
    todo = [n for n in today.needs if not n.confidential]
    facts += [f"{_TO_DO}{_need(n)}" for n in todo[:_SHOWN]]
    if len(todo) > _SHOWN:
        facts.append(f"HR has {len(todo)} things to do in all.")
    facts += _training(today)[:_SHOWN] or ["No mandatory training is late."]
    facts += _training_total(today)
    facts += _sessions(today)[:_SHOWN]
    facts += _sessions_total(today)
    facts += [
        f"{s.joiner_name} has {s.late_steps} late steps, the oldest {days(s.days_late)} late, "
        f"waiting on {', '.join(s.waiting_on)}."
        for s in _late(today)[:MAX_POINTS]
    ]
    for item in today.coming_up[:_SHOWN]:
        when = (
            "today" if item.day == today.day else f"on {item.day:%A} {item.day.day} {item.day:%B}"
        )
        facts.append(f"Coming up {when}: {item.joiner_name}, {item.title} ({item.detail}).")
    return facts


def _labelled(today: TodayOut, labels: Mapping[uuid.UUID, str]) -> TodayOut:
    """The same day with each joiner's label for a name, so two people may share a name."""
    needs = [n.model_copy(update={"joiner_name": labels[n.assignment_id]}) for n in today.needs]
    stuck, coming_up = [], []
    for s in today.stuck:
        label = labels[s.assignment_id]
        owners = [label if owner == s.joiner_name else owner for owner in s.waiting_on]
        stuck.append(s.model_copy(update={"joiner_name": label, "waiting_on": owners}))
    for c in today.coming_up:
        label = labels[c.assignment_id]
        detail = label if c.detail == c.joiner_name else c.detail
        coming_up.append(c.model_copy(update={"joiner_name": label, "detail": detail}))
    return today.model_copy(update={"needs": needs, "stuck": stuck, "coming_up": coming_up})


def gather_today(today: TodayOut, rows: Sequence[HrJoinerOut], known: HrFacts) -> HrFacts:
    """Today's facts, with people hidden behind labels. Every joiner has one, however many."""
    joiners = {
        f"J{n}": HrCitationOut(text=row.full_name, assignment_id=row.assignment_id)
        for n, row in enumerate(rows, start=1)
    }
    labels = {c.assignment_id: label for label, c in joiners.items() if c.assignment_id}
    # These sentences only ever hold full names, so parts of names are left alone. A manager
    # called May must not change a date.
    others = {row.manager_name for row in rows} | {row.buddy_name for row in rows}
    names = {name: known.private_names[name] for name in others if name}
    lines = [redact(text, names) for text in _facts(_labelled(today, labels))]
    facts = {f"F{n}": text for n, text in enumerate(lines, start=1)}
    return replace(known, joiners=joiners, facts=facts)


def _headline_fact(known: HrFacts) -> str:
    """The first thing HR has to do, or else how everyone is doing."""
    todo = (label for label, text in known.facts.items() if text.startswith(_TO_DO))
    return next(todo, next(iter(known.facts)))


def _must_include(known: HrFacts) -> list[str]:
    """Late mandatory training may never be left out. The total counts when there is one."""
    total = [label for label, text in known.facts.items() if _TRAINING_TOTAL in text]
    return total or [label for label, text in known.facts.items() if _TRAINING_LATE in text]


def _prompt(known: HrFacts) -> str:
    facts = "\n".join(f"{label}: {text}" for label, text in known.facts.items())
    include = " or ".join(_must_include(known)) or "none"
    return f"FACTS\n{facts}\n\nHEADLINE\n{_headline_fact(known)}\n\nMUST INCLUDE\n{include}"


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
            verb = "needs" if len(today.stuck) == 1 else "need"
            headline = f"Nothing waits on you, but {_people(len(today.stuck))} {verb} help."
        else:
            headline = "Everyone is on track and nothing needs you today."
        points = _training_total(today) or _training(today)[:1]
        points += _sessions_total(today) or _sessions(today)[:1]
        points += [
            f"{s.joiner_name} needs the most help: {s.late_steps} steps late, "
            f"up to {days(s.days_late)}, "
            f"waiting on {', '.join(s.waiting_on)}."
            for s in _late(today)[:1]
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


def _new_points(draft: BriefDraft) -> list[Sentence]:
    """Leaves out a sentence that repeats a fact already used."""
    seen, points = {draft.headline.fact}, []
    for point in draft.points:
        if point.fact not in seen:
            points.append(point)
        seen.add(point.fact)
    return points


def _is_valid(draft: BriefDraft, known: HrFacts) -> bool:
    points = _new_points(draft)
    parts = [draft.headline, *points]
    used = [part.fact for part in parts]
    include = _must_include(known)
    return (
        1 <= len(points) <= MAX_POINTS
        and set(used) <= known.facts.keys()
        and draft.headline.fact == _headline_fact(known)
        and (not include or not set(used).isdisjoint(include))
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
    points = _new_points(draft)
    brief = BriefOut(
        headline=known.with_names(draft.headline.text),
        points=[known.with_names(point.text) for point in points],
        citations=[
            HrCitationOut(text=known.cite(part.fact).text.removeprefix(_TO_DO), assignment_id=None)
            for part in (draft.headline, *points)
        ],
        source=source,
        degraded=False,
        generated_at=datetime.now(UTC),
    )
    cache.keep(version_of(known), brief)
    return brief
