"""Writes HR's one-minute brief: the few things that matter most across all of onboarding.

Rules look at every area HR answers for, keep only what is wrong, and rank it, so nothing urgent
depends on the AI noticing it. AI then says each one in a sentence that explains it. The lists on
the page name people, so the brief never does. A sentence that strays from the facts is replaced by
the plain fact, and rules write the whole brief if the AI cannot.
"""

import hashlib
import re
from collections import Counter, OrderedDict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from itertools import count

from pydantic import BaseModel, ConfigDict

from app.ai.client import Label, Provider, generate
from app.ai.hr_assistant import supported_by
from app.ai.lookup import numbers_in
from app.models import OnboardingAssignment, TaskInstance
from app.models.enums import EscalationKind, EscalationStatus, TaskParty
from app.schemas.assistant import Source
from app.schemas.hr import (
    BriefOut,
    BriefPointOut,
    DepartmentOut,
    EscalationOut,
    HrCitationOut,
    OverviewOut,
    TodayOut,
)
from app.services.progress import is_overdue, waiting_on
from app.services.today import days

_MOST_POINTS = 5
_SOON = "next 7 days"
_AHEAD = re.compile(r"\b(?:due|starts?|starting|joins?)\b", re.IGNORECASE)
_KEPT = 50
# Words that carry the point of a fact, so a sentence about it must keep them.
_POINT = ("mandatory training", "slipping", "urgent")
_VERB = re.compile(r"\b(?:is|are|has|have|had|waits?|cannot|starts?|falls?|were|was)\b")
# Short enough for two lines, and light enough to read once.
_LONGEST = 130
_MOST_NUMBERS = 3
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

SYSTEM = """You brief a senior HR leader who has one minute to see what matters most in onboarding.
They already have lists of people, so never write about one person.

You get the most important issues, most urgent first, each with its facts. Write exactly one
sentence for each issue, in the same order, using only the facts of that issue.
Always use the first fact of an issue, and one more if it explains more. Say the first number of
every fact you use, with what it counts. Give the F labels you used in "facts", one or two of them.

Each sentence has 8 to 18 words, at most 120 characters and at most three numbers.
Never add a fact, number, cause, effect, deadline or advice that is not in the facts. Copy numbers
exactly. "3 days late" means the date passed 3 days ago. Keep the words "in the next 7 days", and
keep the word "urgent" wherever a fact has it, and only there.
Name at most one department in a sentence.
Write full, natural sentences with a verb and small words like "the" and "are", the way a trusted
colleague speaks. Write "4 joiners are late" and never "4 joiners late". Write numbers as digits.
Example: "The Finance department is behind, with 4 late steps for each joiner against 2 overall."
No headings, no orders, no blame, no
markdown, and no F labels inside a sentence."""


class Sentence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    facts: list[Label]


class BriefDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    points: list[Sentence]


@dataclass(frozen=True)
class Issue:
    """Something wrong, with the facts that show it. The first fact says it on its own."""

    facts: dict[str, str]
    urgent: bool


@dataclass(frozen=True)
class BriefFacts:
    """What matters most, in order. No fact holds anyone's name."""

    issues: tuple[Issue, ...]
    departments: tuple[str, ...]
    # About check-in answers. HR sees it, and the AI never does.
    private: str | None

    def prompt(self) -> str:
        return "\n\n".join(
            "\n".join(["ISSUE", *(f"{label}: {text}" for label, text in issue.facts.items())])
            for issue in self.issues
        )

    def version(self) -> str:
        """Changes whenever a fact changes."""
        return hashlib.sha256(f"{self.private}\n{self.prompt()}".encode()).hexdigest()[:16]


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


# Each area gives the facts of one issue, or nothing when all is well.


def _check_ins(today: TodayOut) -> str | None:
    low = [n for n in today.needs if n.kind == "check_in"]
    if not low:
        return None
    need = "low check-in needs" if len(low) == 1 else "low check-ins need"
    secret = sum(n.confidential for n in low)
    shared = "in confidence" if secret == len(low) else f"{secret} of them in confidence"
    return f"{len(low)} {need} your follow-up{f', {shared}' if secret else ''}."


def _no_access(today: TodayOut) -> Iterator[str]:
    locked = {n.assignment_id for n in today.needs if n.kind == "sign_up"}
    if not locked:
        return
    first = sum(
        c.kind == "joins" and c.day == today.day and c.assignment_id in locked
        for c in today.coming_up
    )
    if len(locked) == 1:
        yield f"1 joiner cannot sign in{', and their first day is today' if first else ' yet'}."
    else:
        also = f", and {first} of them {'has' if first == 1 else 'have'} their first day today"
        yield f"{_people(len(locked))} cannot sign in{also if first else ' yet'}."


def _messages(items: Sequence[EscalationOut], now: datetime) -> Iterator[str]:
    """HR sends one message to each person, so that is what is counted."""
    if not items:
        return
    age = max((now - i.created_at).days for i in items)
    people = {i.receiver_id or i.id: i for i in sorted(items, key=lambda i: i.severity == "high")}
    waiting = list(people.values())
    urgent = sum(i.severity == "high" for i in waiting)
    one = len(waiting) == 1
    kind = "urgent " if urgent == len(waiting) else ""
    some = f", {urgent} of them urgent" if urgent and not kind else ""
    yield (
        f"{len(waiting)} {kind}{'message is' if one else 'messages are'} waiting for your "
        f"approval{some}."
    )
    if age:
        yield f"The oldest message has waited {days(age)} for approval."
    (name, number), *others = Counter(i.department for i in waiting).most_common()
    if one:
        return
    if not others:
        yield f"All {number} messages are about the {name} department."
    elif others[0][1] < number:
        yield f"{number} messages are about the {name} department, more than any other."


def _training(late: Late, today: TodayOut) -> Iterator[str]:
    behind = [s.training_days_late for s in today.stuck if s.training]
    if not behind:
        return
    verb = "is" if len(behind) == 1 else "are"
    yield (
        f"{len(behind)} of {_people(today.figures.joiners)} {verb} late on mandatory "
        f"training, by up to {days(max(behind))}."
    )
    (name, number), *others = Counter(
        name for name, _, t in late if t.definition.is_compliance
    ).most_common()
    if others and others[0][1] < number:
        yield f"{number} late mandatory trainings are in the {name} department, the most of any."


def _not_ready(today: TodayOut) -> Iterator[str]:
    joining = [c for c in today.coming_up if c.kind == "joins"]
    left = sum(not c.ready for c in joining)
    if left:
        verb = "starts" if len(joining) == 1 else "start"
        state = "and is not ready" if len(joining) == 1 else f"and {left} of them are not ready"
        yield f"{_people(len(joining))} {verb} in the next 7 days, {state}."


def _department(department: DepartmentOut, average: float, late: Late) -> Iterator[str]:
    name = department.name
    yield (
        f"The {name} department is behind, with {_each(department.overdue, department.joiners)} "
        f"late steps for each joiner, against {f'{average:.1f}'.removesuffix('.0')} across the "
        "company."
    )
    owners = Counter(owner for place, owner, _ in late if place == name)
    owner, number = owners.most_common(1)[0]
    yield (
        f"{number} of the {department.overdue} late steps in the {name} department "
        f"{_wait(number)} on {_OWNER[owner]}."
    )


def _lagging(departments: Sequence[DepartmentOut], late: Late) -> list[list[str]]:
    """Departments with more late steps for each joiner than the company has, worst first."""
    joiners = sum(d.joiners for d in departments)
    if not late or len(departments) < 2:
        return []
    average = len(late) / joiners
    behind = [d for d in departments if d.overdue / d.joiners > average]
    return [list(_department(d, average, late)) for d in sorted(behind, key=_most_stuck)]


def _blocker(late: Late, today: TodayOut) -> Iterator[str]:
    if not late:
        return
    owners = Counter(owner for _, owner, _ in late).most_common()
    most = [owner for owner, number in owners if number == owners[0][1]]
    if len(most) == 1:
        yield (
            f"{owners[0][1]} of the {len(late)} late steps {_wait(owners[0][1])} on "
            f"{_OWNER[most[0]]}, more than on anyone else."
        )
    else:
        names = " and ".join(_OWNER[owner] for owner in most[:2])
        yield f"{owners[0][1]} late steps each wait on {names}, more than on most others."
    steps = Counter(task.definition.title for _, _, task in late).most_common()
    title, number = steps[0]
    if number > 1 and (len(steps) == 1 or steps[1][1] < number):
        yield (
            f"{title} is the most common late step, late for {number} of "
            f"{_people(today.figures.joiners)}."
        )


def _against_plan(gap: int) -> str:
    points = "1 point" if abs(gap) == 1 else f"{abs(gap)} points"
    return "on plan" if gap == 0 else f"{points} {'behind' if gap > 0 else 'ahead of'} plan"


def _slipping(overview: OverviewOut) -> Iterator[str]:
    gaps = [d.planned - d.percent for d in overview.daily_progress]
    if len(gaps) <= 7 or gaps[-1] <= max(0, gaps[-8]):
        return
    yield (
        f"Onboarding is slipping, {_against_plan(gaps[-1])} today, against "
        f"{_against_plan(gaps[-8])} a week ago."
    )
    now = sum(d.completed_last_7_days for d in overview.departments)
    before = sum(d.completed_previous_7_days for d in overview.departments)
    if now < before:
        yield f"{now} steps were finished in the past week, against {before} the week before."


def _little_support(today: TodayOut, waiting: Sequence[EscalationOut]) -> Iterator[str]:
    missed = sum(bool(s.sessions) for s in today.stuck)
    if missed:
        have = "has" if missed == 1 else "have"
        yield f"{_people(missed)} {have} missed time with a manager or buddy."
    ignored = sum(i.kind == EscalationKind.ALERT_UNANSWERED for i in waiting)
    if ignored:
        alerts = "risk alert has" if ignored == 1 else "risk alerts have"
        yield f"{ignored} {alerts} had no response from a manager."


def gather_brief(
    overview: OverviewOut,
    joiners: Sequence[OnboardingAssignment],
    today: TodayOut,
    queue: Sequence[EscalationOut],
) -> BriefFacts:
    """Looks at every area, most urgent first, and keeps the first few that have a problem."""
    late = _late_steps(joiners, today.day)
    waiting = [
        i
        for i in queue
        if i.status != EscalationStatus.SENT
        and not i.confidential
        and i.kind != EscalationKind.LOW_CHECK_IN
    ]
    lagging = _lagging(overview.departments, late)
    private, no_access = _check_ins(today), list(_no_access(today))
    ranked: list[tuple[bool, Iterable[str]]] = [
        (True, no_access),
        (True, _messages(waiting, datetime.now(UTC))),
        (True, _training(late, today)),
        # Someone who cannot sign in is the same news.
        (False, [] if no_access else _not_ready(today)),
        (False, lagging[0] if lagging else []),
        (False, _slipping(overview)),
        (False, _blocker(late, today)),
        (False, _little_support(today, waiting)),
        (False, lagging[1] if len(lagging) > 1 else []),
    ]
    found = [(urgent, facts) for urgent, texts in ranked if (facts := list(texts))]
    labels = count(1)
    issues = [
        Issue({f"F{next(labels)}": text for text in facts}, urgent)
        for urgent, facts in found[: _MOST_POINTS - bool(private)]
    ]
    return BriefFacts(tuple(issues), tuple(d.name for d in overview.departments), private)


def _late_steps(joiners: Sequence[OnboardingAssignment], today: date) -> Late:
    return [
        (a.employee.department.name, owner, task)
        for a in joiners
        for task in a.tasks
        if is_overdue(task, today) and (owner := waiting_on(task))
    ]


# Writing the brief


def _brief(known: BriefFacts, sentences: Sequence[Sentence], source: Source | None) -> BriefOut:
    points = [
        BriefPointOut(text=sentence.text.strip(), urgent=issue.urgent)
        for issue, sentence in zip(known.issues, sentences, strict=True)
    ]
    if known.private:
        points.insert(0, BriefPointOut(text=known.private, urgent=True))
    if not points:
        text = "Onboarding is going well. No step is late and no message is waiting."
        points = [BriefPointOut(text=text, urgent=False)]
    return BriefOut(
        points=points,
        citations=[
            HrCitationOut(text=issue.facts[label], assignment_id=None)
            for issue, sentence in zip(known.issues, sentences, strict=True)
            for label in dict.fromkeys(sentence.facts)
            if source
        ],
        source=source or "fallback",
        # With nothing to explain, there is nothing for the AI to add.
        degraded=source is None and bool(known.issues),
        generated_at=datetime.now(UTC),
    )


def _plain(issue: Issue) -> Sentence:
    label, text = next(iter(issue.facts.items()))
    return Sentence(text=text, facts=[label])


def brief_by_rules(known: BriefFacts) -> BriefOut:
    """Complete on its own, so the page never waits for the AI."""
    return _brief(known, [_plain(issue) for issue in known.issues], None)


def _about(text: str, departments: Sequence[str]) -> set[str]:
    """Departments named in a sentence. "The HR team" is an owner, not a department."""
    return {d for d in departments if re.search(rf"\b{re.escape(d)}\b(?! team)", text)}


def _says(text: str, fact: str) -> bool:
    """Whether a sentence gives the figure of a fact it cites, so two facts cannot blend."""
    numbers = numbers_in(fact)
    if numbers and numbers[0] not in numbers_in(text):
        return False
    # "5 cannot sign in, and 2 of them start today" must not become "5 start today".
    if "today" in fact and "today" in text and not set(numbers) <= set(numbers_in(text)):
        return False
    if "up to" in fact and numbers[-1] in numbers_in(text) and "up to" not in text:
        return False
    # What lies ahead must be said to be due or to start, or late things would seem to lie ahead.
    if _SOON in fact and not _AHEAD.search(text):
        return False
    # A comparison must say what it compares with.
    whole = re.compile(r"\b(?:across|company|overall|average|everywhere)\b", re.IGNORECASE)
    if "across the company" in fact and numbers[-1] in numbers_in(text) and not whole.search(text):
        return False
    # A rate without "for each joiner" would read as a total.
    return not _PER_JOINER.search(fact) or bool(_PER_JOINER.search(text))


def _is_true(part: Sentence, facts: dict[str, str], departments: Sequence[str]) -> bool:
    text, used = part.text.strip(), set(part.facts)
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
    if not _VERB.search(text) or any((p in text.lower()) != (p in source) for p in _POINT):
        return False
    # Managers or IT support are not a department.
    if "department" in text.lower() and "department" not in source:
        return False
    named, known_there = _about(text, departments), _about(source, departments)
    if len(known_there) > 1 or not named <= known_there:
        return False
    return supported_by(text, source) and all(_says(text, facts[label]) for label in used)


def _checked(draft: BriefDraft, known: BriefFacts) -> list[Sentence | None]:
    """For each issue, the AI's sentence if it holds up."""
    return [
        next((p for p in draft.points if _is_true(p, issue.facts, known.departments)), None)
        for issue in known.issues
    ]


def write_brief(known: BriefFacts, providers: list[Provider], cache: BriefCache) -> BriefOut:
    def mostly_true(draft: BriefDraft) -> bool:
        found = _checked(draft, known)
        return 2 * sum(part is not None for part in found) >= len(found)

    if not known.issues:
        return brief_by_rules(known)
    result = generate(providers, SYSTEM, known.prompt(), BriefDraft, mostly_true, {})
    if result is None:
        return brief_by_rules(known)
    draft, source = result
    kept = zip(known.issues, _checked(draft, known), strict=True)
    brief = _brief(known, [part or _plain(issue) for issue, part in kept], source)
    cache.keep(known.version(), brief)
    return brief
