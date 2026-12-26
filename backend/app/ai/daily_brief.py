"""Writes HR's one-minute brief: where onboarding is stuck, why, and where it is heading.

The lists on the page name people. The brief never does: it looks for patterns across departments,
owners and time. Rules find the patterns, and AI joins them into one sentence for each topic. A
sentence that strays from the facts is replaced by the plain fact, and rules write the whole brief
if the AI cannot.
"""

import hashlib
import re
from collections import Counter, OrderedDict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from pydantic import BaseModel, ConfigDict

from app.ai.client import Label, Provider, generate
from app.ai.hr_assistant import numbers_in, supported_by
from app.models import OnboardingAssignment, TaskInstance
from app.models.enums import TaskParty
from app.schemas.hr import (
    BriefOut,
    BriefPointOut,
    BriefTopic,
    DepartmentOut,
    HrCitationOut,
    OverviewOut,
    TodayOut,
)
from app.services.progress import is_overdue, waiting_on
from app.services.today import days

TOPICS: tuple[BriefTopic, ...] = ("where", "cause", "training", "outlook")
_DEPARTMENTS = 4
_SOON = "next 7 days"
_AHEAD = re.compile(r"\b(?:due|starts?|starting|joins?)\b", re.IGNORECASE)
_KEPT = 50
# Short enough for two lines, and light enough to read once.
_LONGEST = 130
_MOST_NUMBERS = 3
# With fewer true sentences than this, the AI's answer is not worth keeping.
_ENOUGH = 2
_PER_JOINER = re.compile(r"late steps (?:for (?:each|every)|per|a) joiner")
# "In the next 7 days" is a stretch of time. "In 7 days" and "within 7 days" are deadlines.
_DEADLINE = re.compile(r"\bwithin (?!the next)|\bin (?:7|seven) days\b", re.IGNORECASE)
_OWNER = {
    TaskParty.JOINER: "the joiners themselves",
    TaskParty.MANAGER: "managers",
    TaskParty.BUDDY: "buddies",
    TaskParty.HR: "the HR team",
    TaskParty.IT: "IT support",
}

SYSTEM = """You brief a senior HR leader who has one minute to see the whole picture of onboarding.
They already have lists of people, so never write about one person. Show the pattern.

Write exactly one sentence for each topic, using only the facts under that topic:
"where": which department is most stuck for its size, and what makes it stand out. The first one
listed is the most stuck.
"cause": who or what holds up the most work across the company.
"training": how things stand with mandatory training.
"outlook": whether things are getting better or worse, and what the next days bring.

Each sentence has 10 to 18 words, at most 120 characters and at most three numbers.
Join two facts when that explains more
than one alone, and say what they mean together. Leave out facts that add little. Give the F labels
you used in "facts", one or two of them, never more.
Never add a fact, number, cause, effect, deadline or advice that is not in the facts. Copy numbers
exactly. "3 days late" means the date passed 3 days ago. Keep the words "in the next 7 days".
Name at most one department in a sentence.
Always use the first fact of a topic, and one more if it helps. Say the first number of every fact
you use, with what it counts.
Write calm, complete sentences with a verb, the way a trusted colleague speaks, such as "Onboarding
is slipping, 4 points behind plan against 1 point a week ago, and 3 joiners start soon." No
headings, no orders, no blame, no markdown, and no F labels inside a sentence."""


class Sentence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    facts: list[Label]


class BriefDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    where: Sentence
    cause: Sentence
    training: Sentence
    outlook: Sentence

    def parts(self) -> dict[BriefTopic, Sentence]:
        return {topic: getattr(self, topic) for topic in TOPICS}


@dataclass(frozen=True)
class BriefFacts:
    """For each topic, its facts by label, most telling first. They hold no one's name."""

    topics: dict[BriefTopic, dict[str, str]]
    departments: tuple[str, ...]

    def prompt(self) -> str:
        return "\n\n".join(
            "\n".join([topic.upper(), *(f"{label}: {text}" for label, text in facts.items())])
            for topic, facts in self.topics.items()
        )

    def version(self) -> str:
        """Changes whenever a fact changes."""
        return hashlib.sha256(self.prompt().encode()).hexdigest()[:16]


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


# Finding the patterns

Late = Sequence[tuple[str, TaskParty, TaskInstance]]


def _people(number: int) -> str:
    return f"{number} joiner" if number == 1 else f"{number} joiners"


def _wait(number: int) -> str:
    return "waits" if number == 1 else "wait"


def _each(late: int, joiners: int) -> str:
    return f"{late / joiners:.1f}".removesuffix(".0")


def _most_stuck(department: DepartmentOut) -> tuple[float, str]:
    return -department.overdue / department.joiners, department.name


def _where(departments: Sequence[DepartmentOut], late: Late) -> Iterator[str]:
    stuck = sorted((d for d in departments if d.overdue), key=_most_stuck)
    if not stuck:
        yield "No department has late steps."
        return
    total, joiners = len(late), sum(d.joiners for d in departments)
    for d in stuck[:_DEPARTMENTS]:
        owners = Counter(owner for name, owner, _ in late if name == d.name)
        owner, number = owners.most_common(1)[0]
        yield (
            f"The {d.name} department has {_each(d.overdue, d.joiners)} late steps for each "
            f"joiner, against {_each(total, joiners)} across the company."
        )
        yield (
            f"The {d.name} department has {d.overdue} of the {total} late steps, and "
            f"{number} of those {_wait(number)} on {_OWNER[owner]}."
        )
    if len(stuck) > _DEPARTMENTS:
        yield f"{len(stuck) - _DEPARTMENTS} more departments have late steps too."


def _cause(late: Late, today: TodayOut) -> Iterator[str]:
    if not late:
        yield "Nothing is holding up onboarding, because no step is late."
        return
    owners = Counter(owner for _, owner, _ in late).most_common()
    most = [owner for owner, number in owners if number == owners[0][1]]
    if len(most) == 1:
        yield (
            f"{owners[0][1]} of the {len(late)} late steps {_wait(owners[0][1])} on "
            f"{_OWNER[most[0]]}, more than on anyone else."
        )
    else:
        names = " and ".join(_OWNER[owner] for owner in most)
        yield f"The {len(late)} late steps wait mostly on {names}, {owners[0][1]} each."
    steps = Counter(task.definition.title for _, _, task in late).most_common()
    title, number = steps[0]
    if number > 1:
        shared = len(steps) > 1 and steps[1][1] == number
        rank = "one of the most common late steps" if shared else "the most common late step"
        yield f"{title} is {rank}, late for {number} of {_people(today.figures.joiners)}."
    else:
        yield "No step is late for more than one joiner, so there is no shared weak spot."
    missed = sum(bool(s.sessions) for s in today.stuck)
    if missed:
        have = "has" if missed == 1 else "have"
        yield f"{_people(missed)} {have} missed time with a manager or buddy."


def _training(late: Late, today: TodayOut) -> Iterator[str]:
    behind = [s.training_days_late for s in today.stuck if s.training]
    if behind:
        verb = "is" if len(behind) == 1 else "are"
        places = Counter(name for name, _, t in late if t.definition.is_compliance)
        name, number = places.most_common(1)[0]
        where = f", all in the {name} department" if len(places) == 1 and len(behind) > 1 else ""
        where = f", in the {name} department" if len(behind) == 1 else where
        yield (
            f"{len(behind)} of {_people(today.figures.joiners)} {verb} late on mandatory "
            f"training, by up to {days(max(behind))}{where}."
        )
        if len(places) > 1:
            yield (
                f"The {name} department has {number} of the {places.total()} late mandatory "
                "trainings, the most of any department."
            )
    else:
        yield "Nobody is late on mandatory training."
    due = sum(c.kind == "training" for c in today.coming_up)
    if due:
        fall = "mandatory training falls" if due == 1 else "mandatory trainings fall"
        yield f"{due} more {fall} due in the next 7 days."


def _against_plan(gap: int) -> str:
    points = "1 point" if abs(gap) == 1 else f"{abs(gap)} points"
    return "on plan" if gap == 0 else f"{points} {'behind' if gap > 0 else 'ahead of'} plan"


def _outlook(overview: OverviewOut, today: TodayOut) -> Iterator[str]:
    gaps = [d.planned - d.percent for d in overview.daily_progress]
    if len(gaps) > 7:
        now, before = gaps[-1], gaps[-8]
        trend = "slipping" if now > before else "catching up" if now < before else "holding steady"
        yield (
            f"Onboarding is {trend}: {_against_plan(now)} today, against "
            f"{_against_plan(before)} a week ago."
        )
    now = sum(d.completed_last_7_days for d in overview.departments)
    before = sum(d.completed_previous_7_days for d in overview.departments)
    yield f"Joiners finished {now} steps this past week, against {before} the week before."
    joining = [c for c in today.coming_up if c.kind == "joins"]
    if joining:
        verb = "starts" if len(joining) == 1 else "start"
        gaps_left = sum(not c.ready for c in joining)
        state = f"{gaps_left} of them not ready" if gaps_left else "all of them ready"
        yield f"{_people(len(joining))} {verb} in the next 7 days, {state}."
    else:
        yield "Nobody starts in the next 7 days."


def gather_brief(
    overview: OverviewOut,
    joiners: Sequence[OnboardingAssignment],
    today: TodayOut,
) -> BriefFacts:
    late = _late_steps(joiners, today.day)
    found = {
        "where": _where(overview.departments, late),
        "cause": _cause(late, today),
        "training": _training(late, today),
        "outlook": _outlook(overview, today),
    }
    topics: dict[BriefTopic, dict[str, str]] = {}
    number = 0
    for topic in TOPICS:
        topics[topic] = {}
        for text in found[topic]:
            number += 1
            topics[topic][f"F{number}"] = text
    return BriefFacts(topics, tuple(d.name for d in overview.departments))


def _late_steps(joiners: Sequence[OnboardingAssignment], today: date) -> Late:
    return [
        (a.employee.department.name, owner, task)
        for a in joiners
        for task in a.tasks
        if is_overdue(task, today) and (owner := waiting_on(task))
    ]


# Writing the brief


def brief_by_rules(known: BriefFacts) -> BriefOut:
    """Complete on its own, so the page never waits for the AI."""
    return BriefOut(
        points=[
            BriefPointOut(topic=topic, text=next(iter(facts.values())))
            for topic, facts in known.topics.items()
        ],
        citations=[],
        source="fallback",
        degraded=True,
        generated_at=datetime.now(UTC),
    )


def _about(text: str, departments: Sequence[str]) -> set[str]:
    """Departments named in a sentence. "The HR team" is an owner, not a department."""
    return {d for d in departments if re.search(rf"\b{re.escape(d)}\b(?! team)", text)}


def _says(text: str, fact: str) -> bool:
    """Whether a sentence gives the figure of a fact it cites, so two facts cannot blend."""
    numbers = numbers_in(fact)
    if numbers and numbers[0] not in numbers_in(text):
        return False
    # What lies ahead must be said to be due or to start, or late things would seem to lie ahead.
    if _SOON in fact and not _AHEAD.search(text):
        return False
    # A rate without "for each joiner" would read as a total.
    return not _PER_JOINER.search(fact) or bool(_PER_JOINER.search(text))


def _is_true(topic: BriefTopic, part: Sentence, known: BriefFacts) -> bool:
    text, facts, used = part.text.strip(), known.topics[topic], set(part.facts)
    if not text or len(text) > _LONGEST or _DEADLINE.search(text):
        return False
    if not 1 <= len(used) <= 2 or not used <= facts.keys() or next(iter(facts)) not in used:
        return False
    if len(set(numbers_in(text.replace(_SOON, "")))) > _MOST_NUMBERS:
        return False
    if _SOON in text and not any(_SOON in facts[label] for label in used):
        return False
    # One department at a time, so its numbers cannot be given to another.
    source = " ".join(facts[label] for label in used)
    named, known_there = _about(text, known.departments), _about(source, known.departments)
    if len(known_there) > 1 or not named <= known_there:
        return False
    return supported_by(text, source) and all(_says(text, facts[label]) for label in used)


def _checked(draft: BriefDraft, known: BriefFacts) -> dict[BriefTopic, Sentence]:
    """The AI's sentences that hold up. Rules say the rest."""
    return {t: part for t, part in draft.parts().items() if _is_true(t, part, known)}


def write_brief(known: BriefFacts, providers: list[Provider], cache: BriefCache) -> BriefOut:
    def mostly_true(draft: BriefDraft) -> bool:
        return len(_checked(draft, known)) >= _ENOUGH

    result = generate(providers, SYSTEM, known.prompt(), BriefDraft, mostly_true, {})
    if result is None:
        return brief_by_rules(known)
    draft, source = result
    parts = _checked(draft, known)
    for topic, facts in known.topics.items():
        label, text = next(iter(facts.items()))
        parts.setdefault(topic, Sentence(text=text, facts=[label]))
    brief = BriefOut(
        points=[BriefPointOut(topic=t, text=parts[t].text.strip()) for t in TOPICS],
        citations=[
            HrCitationOut(text=known.topics[topic][label], assignment_id=None)
            for topic in TOPICS
            for label in dict.fromkeys(parts[topic].facts)
        ],
        source=source,
        degraded=False,
        generated_at=datetime.now(UTC),
    )
    cache.keep(known.version(), brief)
    return brief
