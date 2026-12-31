"""Works out answers from the records, without AI, and checks AI answers against them.

A common question such as "What is waiting on me?" has one right answer. Rules find it, the AI must
say all of it, and the rules' own words are shown when no AI does.
"""

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from functools import cache

from app.models.enums import ReadinessBand, TaskParty

MOST_PEOPLE = 10
# More than this is too much for a short answer, so the names of the people are enough.
_MOST_TITLES = 8
# Nobody acts on a longer list of advice.
MOST_ACTIONS = 4

NUMBER_WORDS = {
    word: str(number)
    for number, word in enumerate("one two three four five six seven eight nine ten".split(), 1)
}
_BAND = {
    ReadinessBand.ON_TRACK: "on track",
    ReadinessBand.AT_RISK: "at risk",
    ReadinessBand.DELAYED: "delayed",
}
_MONTHS = (
    "January February March April May June July August September October November December".split()
)
_MONTH = "|".join(f"{m[:3]}(?:{m[3:]})?" for m in _MONTHS)
_DATE = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\W+(?:of )?({_MONTH})\b|\b({_MONTH})\W+(\d{{1,2}})\b", re.I
)
_SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n+")
_ENDS = re.compile(r"[.!?][)\"'”’]*$")
# No sentence ends with one of these, so the words after it are missing.
_LEFT_OPEN = re.compile(
    r"\b(?:and|or|but|nor|the|a|an|of|as|than|because|whose|their|your|our|its|is|are)[.!?](?=\W|$)"
)

# Who a step waits on, as an answer says it.
_NAMED_PARTY = {
    TaskParty.MANAGER: re.compile(r"\bmanagers?\b|\bM\d+\b", re.IGNORECASE),
    TaskParty.BUDDY: re.compile(r"\bbudd(?:y|ies)\b", re.IGNORECASE),
    TaskParty.HR: re.compile(r"\bHR\b"),
    TaskParty.IT: re.compile(r"\bIT\b"),
}
# "Ask their manager about it": the person who is asked must be the one it waits on.
_CHASING = re.compile(
    r"\b(?:remind|ask|chase|nudge|contact|follow(?:ing)? up with|check(?:ing)? with)\b", re.I
)
_YOU = re.compile(r"\b(?:you|me)\b", re.IGNORECASE)
_WAITING = re.compile(r"\b(?:waiting|waits?|depends?|depending|pending) (?:on|for|with)\b", re.I)
# The same in a question. "it" is a word too, so IT must be in capitals or come at the end.
_ASKED_PARTY = {
    TaskParty.MANAGER: re.compile(r"\bmanagers?\b", re.IGNORECASE),
    TaskParty.BUDDY: re.compile(r"\bbudd(?:y|ies)\b", re.IGNORECASE),
    TaskParty.HR: re.compile(r"\bhr\b", re.IGNORECASE),
    TaskParty.IT: re.compile(r"\bIT\b|\bit(?: support| team|\?|$)"),
}
# A joiner may ask anyone for help.
_NEVER_CHASE = (TaskParty.JOINER, None)
_ASKED_ME = re.compile(r"\b(?:me|us|my side|our side|my approval)\b", re.IGNORECASE)
_ASKS_WAITING = re.compile(
    r"\b(?:waiting|waits?|stuck|pending|blocked|depends?) (?:on|for|with|by|from)\b"
    r"|\bhold(?:s|ing)?\b.*\bup\b|\bneeds?\b.*\bfrom\b",
    re.IGNORECASE,
)
_LATE = re.compile(r"\b(?:late|overdue|behind|missed|delay(?:s|ed)?)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Found:
    """The answer the records give, in plain words."""

    text: str
    # The sources it came from.
    labels: tuple[str, ...]
    # Every title, label or number that a complete answer says.
    must_say: tuple[str, ...] = ()
    # The only people an answer may name, when it is a list of people.
    only: tuple[str, ...] | None = None
    # An answer may give no number that is not in `text`.
    exact: bool = False
    # The question asks for something that must not be shown.
    private: bool = False


@cache
def mention(title: str) -> re.Pattern[str]:
    """Finds a title however it is punctuated: "A & B (C)", "A and B", "a–b"."""
    if title in NUMBER_WORDS.values():
        word = next(w for w, digit in NUMBER_WORDS.items() if digit == title)
        return re.compile(rf"\b(?:{title}|{word})\b", re.IGNORECASE)
    words = [w for w in re.findall(r"\w+", re.sub(r"\(.*?\)", "", title)) if w.lower() != "and"]
    return re.compile(rf"\b{r'\W+(?:and\W+)?'.join(map(re.escape, words))}\b", re.IGNORECASE)


def numbers_in(text: str) -> list[str]:
    """The numbers a text gives, in digits or as words. The labels of people do not count."""
    digits = re.sub(r"\w+", lambda m: NUMBER_WORDS.get(m[0].lower(), m[0]), text)
    return re.findall(r"\d+", re.sub(r"\b[JM]\d+\b", "", digits))


def says_all(text: str, needed: Iterable[str]) -> bool:
    return all(mention(title).search(text) for title in needed)


def without(text: str, titles: Iterable[str]) -> str:
    """The text around the titles, since a title may hold any word."""
    for title in sorted(titles, key=len, reverse=True):
        text = mention(title).sub("…", text)
    return text


def is_whole(text: str) -> bool:
    """An answer that stops in the middle has no full stop, or has one after a word like "and"."""
    return bool(_ENDS.search(text.strip())) and not _LEFT_OPEN.search(text)


def dates_in(text: str) -> set[tuple[int, str]]:
    return {
        (int(day or late_day), (month or early_month)[:3].lower())
        for day, month, early_month, late_day in _DATE.findall(text)
    }


def day_text(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


def right_owners(
    text: str, waits: Mapping[str, Collection[TaskParty]], reader: TaskParty | None = None
) -> bool:
    """A sentence on one step must say the right person it waits on.

    `waits` gives who each step waits on. "You" is the reader.
    """
    # Longest first, so a title inside another one is not found by itself.
    titles = sorted(waits, key=len, reverse=True)
    for sentence in _SENTENCE.split(text):
        words = _WAITING if _WAITING.search(sentence) or reader in _NEVER_CHASE else _CHASING
        if not words.search(sentence):
            continue
        named, rest = [], sentence
        for title in titles:  # One by one, to see which ones are there.
            rest, times = mention(title).subn("…", rest)
            if times:
                named.append(title)
        waiting = words.search(rest)
        if len(named) != 1 or waiting is None:
            continue
        after = rest[waiting.end() :]
        parties = {party for party, words in _NAMED_PARTY.items() if words.search(after)}
        if reader is not None and _YOU.search(after):
            parties.add(reader)
        if parties and not parties & set(waits[named[0]]):
            return False
    return True


# Questions about people


@dataclass(frozen=True)
class Person:
    """One joiner, by label. Nothing here is private."""

    label: str
    role: str
    day: int
    done: int
    planned: int
    band: ReadinessBand
    late: Mapping[TaskParty, Sequence[str]]
    # Mandatory training that is late.
    training: Sequence[str]
    # What the manager has to do now, late or not.
    to_do: Sequence[str]
    has_buddy: bool
    needs_help: bool
    notes: str
    # The label of their manager, when the reader has several.
    manager: str | None = None
    # What the reader can do for them, most useful first, and the words an answer must hold.
    actions: Sequence[str] = ()
    action_words: Sequence[str] = ()

    def owner(self, party: TaskParty, reader: TaskParty) -> str:
        if party == reader:
            return "you"
        names = {
            TaskParty.JOINER: "them",
            TaskParty.MANAGER: self.manager or "their manager",
            TaskParty.BUDDY: "their buddy",
            TaskParty.HR: "the HR team",
            TaskParty.IT: "IT support",
        }
        return names[party]

    def late_text(self, reader: TaskParty) -> str:
        return "; ".join(
            f"{', '.join(titles)} (waiting on {self.owner(party, reader)})"
            for party, titles in self.late.items()
        )

    def about(self, reader: TaskParty) -> str:
        """Everything the reader may know, in sentences."""
        when = f"day {self.day} of 90" if self.day > 0 else f"{-self.day} days before joining"
        text = f"{self.label} is {_BAND[self.band]}. They are a {self.role} on {when}"
        if self.role[:1].upper() in "AEIOU":
            text = text.replace("are a ", "are an ", 1)
        text += f", with {self.done}% complete and {self.planned}% planned by today. "
        late = self.late_text(reader)
        text += f"Late steps: {late}." if late else "None of their steps is late."
        if self.notes:
            text += f" Also: {self.notes}."
        return text if self.has_buddy else f"{text} They have no buddy yet."

    def reasons(self, reader: TaskParty) -> str:
        parts = [part for part in (self.late_text(reader), self.notes) if part]
        return "; ".join(parts) or f"{self.done}% complete, {self.planned}% planned by today"


def _some(people: Sequence[Person]) -> tuple[Sequence[Person], str]:
    more = len(people) - MOST_PEOPLE
    return people[:MOST_PEOPLE], f" And {more} more." if more > 0 else ""


def _joined(items: Sequence[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _count(number: int) -> str:
    return "1 joiner" if number == 1 else f"{number} joiners"


def _listed(
    start: str, titles: Mapping[str, Sequence[str]], people: Sequence[Person], only: bool = True
) -> Found:
    """ "Start: J1 (A, B); J2 (C)." An answer names each person, and each step if they are few."""
    shown, more = _some(people)
    lines = [
        f"{p.label} ({', '.join(titles[p.label])})" if titles.get(p.label) else p.label
        for p in shown
    ]
    labels = tuple(p.label for p in shown)
    steps = tuple(dict.fromkeys(t for p in shown for t in titles.get(p.label, ())))
    must = labels + (steps if len(steps) <= _MOST_TITLES else ())
    return Found(f"{start}: {'; '.join(lines)}.{more}", labels, must, labels if only else None)


def _nobody(text: str, everyone: Sequence[Person]) -> Found:
    return Found(text, tuple(p.label for p in everyone[:MOST_PEOPLE]), only=())


def _waiting_on(
    party: TaskParty, reader: TaskParty, scope: Sequence[Person], with_late: bool
) -> Found:
    who = {
        TaskParty.JOINER: "the joiners themselves",
        TaskParty.MANAGER: "their manager",
        TaskParty.BUDDY: "their buddy",
        TaskParty.HR: "the HR team",
        TaskParty.IT: "IT support",
    }[party]
    if party == reader:
        who = "you"
    if party == TaskParty.MANAGER == reader and not with_late:
        titles = {p.label: list(dict.fromkeys([*p.late.get(party, ()), *p.to_do])) for p in scope}
        start, none = "Waiting on you now", "Nothing is waiting on you right now."
    else:
        titles = {p.label: list(p.late.get(party, ())) for p in scope}
        start, none = f"Late and waiting on {who}", f"Nothing late is waiting on {who}."
    people = [p for p in scope if titles[p.label]]
    return _listed(start, titles, people) if people else _nobody(none, scope)


_PRIVATE = re.compile(
    r"\b(?:say|said|wrote|write|answer(?:ed)?|comment(?:s|ed)?|rat(?:e|ed|ing)|response)\b.*"
    r"\b(?:survey|check-?ins?|pulse|feedback)\b|\b(?:survey|check-?in|pulse|feedback)\b.*"
    r"\b(?:say|said|wrote|answer(?:ed)?|comment|rat(?:e|ed|ing)|response)\b",
    re.IGNORECASE,
)
_NO_BUDDY = re.compile(
    r"\b(?:no|without|not|n't|missing|needs?|lacks?)\b[^?]{0,25}\bbudd(?:y|ies)\b"
    r"|\bbudd(?:y|ies)\b[^?]{0,20}\b(?:missing|not)\b",
    re.IGNORECASE,
)
_HOW_MANY = re.compile(
    r"^\W*(?:how many|what is the number of)\W+(?:new |active |total )*"
    r"(?:joiners?|people|employees|candidates|hires|joinees?)\W*"
    r"(?:(?:do|are|is|have|we|i|there|now|being|onboarded|onboarding|on|my|our|team|currently|"
    r"right|in|total|the|of)\W*)*$",
    re.IGNORECASE,
)
_TRAINING = re.compile(r"\b(?:mandatory|compliance|posh|pii)\b", re.IGNORECASE)
_NOT_DONE = re.compile(
    r"\b(?:late|overdue|behind|not|n't|missed|missing|pending|incomplete|yet)\b|n't\b", re.I
)
_MY_WORK = re.compile(
    r"\bwhat (?:should|must|do|can) (?:i|we)\b.*\bdo\b|\bmy (?:tasks?|steps?|to-?dos?|work)\b",
    re.IGNORECASE,
)
# "How can I support J1?" asks for something to do, not for a list of what is late.
_ADVICE = re.compile(
    r"\bhow (?:can|do|should|could|might) (?:i|we)\b.*\b(?:help|support|unblock|move|fix|get)\b"
    r"|\bwhat (?:should|can|could|must|do) (?:i|we)\b.*\b(?:do|help|support)\b"
    r"|\b(?:suggest|recommend|advise|advice|next steps?|actions?)\b",
    re.IGNORECASE,
)
_ABOUT_MANAGERS = re.compile(r"\b(?:which|what|who)\b[^?]*\bmanagers?\b", re.IGNORECASE)
_HELP = re.compile(
    r"\b(?:attention|help|support|struggling|worr(?:y|ied)|urgent|priorit\w+|first|risk)\b",
    re.IGNORECASE,
)
_STATUS = {
    ReadinessBand.ON_TRACK: re.compile(r"\bon[ -]track\b|\bdoing (?:well|fine|good)\b", re.I),
    ReadinessBand.AT_RISK: re.compile(r"\bat[ -]risk\b", re.IGNORECASE),
    ReadinessBand.DELAYED: re.compile(r"\bdelayed\b", re.IGNORECASE),
}
_LISTS = re.compile(r"\b(?:which|who|how many|list|show|anyone|anybody|any|all)\b", re.IGNORECASE)
_HOW_ARE_THEY = re.compile(
    r"\b(?:how|status|update|progress|doing|going|tell me|about|summary)\b", re.IGNORECASE
)
_IS_ON_TRACK = re.compile(r"\b(?:is|are)\b.*\b(?:track|behind|late|delayed|risk|okay|ok)\b", re.I)


def look_up(question: str, people: Sequence[Person], reader: TaskParty) -> Found | None:
    """The answer to a common question about joiners. None when no rule fits the question.

    Names in `question` must already be labels.
    """
    named = [p for p in people if mention(p.label).search(question)]
    if named and _PRIVATE.search(question):
        return Found("What someone answers in a check-in is private.", (), private=True)
    if not people:
        return None
    scope = named or people

    if _NO_BUDDY.search(question) and not _ASKS_WAITING.search(question):
        alone = [p for p in scope if not p.has_buddy]
        if alone:
            return _listed("No buddy has been chosen yet for", {}, alone)
        one = f"{_joined([p.label for p in named])} already" if named else "Every joiner"
        found = _nobody(f"{one} {'have' if len(named) > 1 else 'has'} a buddy.", scope)
        return Found(found.text, found.labels, only=tuple(p.label for p in named))

    if not named and _HOW_MANY.search(question):
        states = [(sum(p.band == b for p in people), name) for b, name in _BAND.items()]
        text = ", ".join(f"{number} {name}" for number, name in states if number)
        labels = tuple(p.label for p in people[:MOST_PEOPLE])
        verb = "is" if len(people) == 1 else "are"
        return Found(
            f"{_count(len(people))} {verb} being onboarded: {text}.", labels, (str(len(people)),)
        )

    if _TRAINING.search(question) and _NOT_DONE.search(question):
        behind = [p for p in scope if p.training]
        if not behind:
            return _nobody("No mandatory training is late.", scope)
        return _listed(
            f"Mandatory training is late for {_count(len(behind))}",
            {p.label: p.training for p in behind},
            behind,
        )

    asks_waiting, asks_late = _ASKS_WAITING.search(question), _LATE.search(question)
    if asks_waiting or (_ABOUT_MANAGERS.search(question) and asks_late):
        after = question[asks_waiting.start() :] if asks_waiting else question
        parties = [party for party, words in _ASKED_PARTY.items() if words.search(after)]
        if _ASKED_ME.search(after) or re.search(r"\bfrom (?:me|us)\b", after, re.IGNORECASE):
            parties = [reader]
        if len(parties) == 1:
            found = _waiting_on(parties[0], reader, scope, bool(asks_late))
            if parties[0] == TaskParty.MANAGER != reader:
                return _by_manager(scope) or found
            return found
    if _ADVICE.search(question) and any(p.actions for p in people):
        return _advice(scope, bool(named))
    if not named and _MY_WORK.search(question):
        return _waiting_on(reader, reader, scope, False)

    if named:
        return _about(question, named, reader)
    return _group(question, people, reader)


def _advice(scope: Sequence[Person], asked: bool) -> Found:
    """What the reader can do for each person, as instructions."""
    people = [p for p in scope if p.actions] or (scope if asked else [])
    lines, must = [], []
    for person in people[:3]:
        state = f"{person.label} is {_BAND[person.band]}"
        if not person.actions:
            lines.append(f"{state}, and nothing needs you right now.")
            must.append(person.label)
            continue
        shown = person.actions[:MOST_ACTIONS]
        lines.append(f"{state}. What you can do: {'; '.join(shown)}.")
        must += [person.label, *person.action_words]
    others = [p.label for p in people[3:MOST_PEOPLE]]
    if others:
        lines.append(f"Then look at {_joined(others)}.")
    labels = tuple(p.label for p in people[:MOST_PEOPLE])
    return Found(" ".join(lines), labels, tuple(dict.fromkeys(must)), labels)


def _by_manager(scope: Sequence[Person]) -> Found | None:
    """Late steps that wait on managers, for a reader who looks after several managers."""
    held: dict[str, list[Person]] = {}
    for person in scope:
        if person.manager and person.late.get(TaskParty.MANAGER):
            held.setdefault(person.manager, []).append(person)
    if not held:
        return None
    lines = [
        f"{manager} for "
        + "; ".join(f"{p.label} ({', '.join(p.late[TaskParty.MANAGER])})" for p in group)
        for manager, group in list(held.items())[:MOST_PEOPLE]
    ]
    labels = tuple(p.label for group in held.values() for p in group)[:MOST_PEOPLE]
    return Found(
        f"Late steps are waiting on: {'. '.join(lines)}.", labels, tuple(held)[:MOST_PEOPLE]
    )


def _about(question: str, named: Sequence[Person], reader: TaskParty) -> Found | None:
    shown = named[:3]
    if not (_HOW_ARE_THEY.search(question) or _IS_ON_TRACK.search(question)):
        return None
    must = [text for p in shown for text in (p.label, _BAND[p.band])]
    late = [t for p in shown for titles in p.late.values() for t in titles]
    if _HOW_ARE_THEY.search(question) and len(late) <= _MOST_TITLES:
        must += late
    labels = tuple(p.label for p in shown)
    return Found(
        " ".join(p.about(reader) for p in shown), labels, tuple(dict.fromkeys(must)), labels
    )


def _group(question: str, people: Sequence[Person], reader: TaskParty) -> Found | None:
    if _LISTS.search(question):
        for band, words in _STATUS.items():
            if words.search(question) and "not " not in question.lower():
                found = [p for p in people if p.band == band]
                if not found:
                    return _nobody(f"No joiner is {_BAND[band]}.", people)
                verb = "is" if len(found) == 1 else "are"
                return _listed(f"{_count(len(found))} {verb} {_BAND[band]}", {}, found)
    if _HELP.search(question) and re.search(r"\b(?:who|which|anyone|whom)\b", question, re.I):
        found = [p for p in people if p.needs_help]
        if not found:
            return _nobody("Everyone is on track. Nobody needs extra attention right now.", people)
        lines = " ".join(f"{p.label} is {_BAND[p.band]}: {p.reasons(reader)}." for p in found[:3])
        others = [p.label for p in found[3:MOST_PEOPLE]]
        lines += f" Then look at {_joined(others)}." if others else ""
        labels = tuple(p.label for p in found[:MOST_PEOPLE])
        # The most urgent person must be there, with what holds them up. The rest may follow later.
        steps = tuple(dict.fromkeys(t for titles in found[0].late.values() for t in titles))
        must = labels[:1] + (steps if len(steps) <= _MOST_TITLES else ())
        return Found(lines, labels, must)
    if _LATE.search(question) and re.search(
        r"\b(?:who|which|what|list|show|any|anyone|how many)\b.*", question, re.IGNORECASE
    ):
        found = [p for p in people if p.late]
        if not found:
            return _nobody("No step is late.", people)
        shown, more = _some(found)
        labels = tuple(p.label for p in shown)
        text = " ".join(f"{p.label}: {p.late_text(reader)}." for p in shown)
        return Found(f"Late steps. {text}{more}", labels, labels, labels)
    return None


def fits(text: str, found: Found | None, people: Collection[str] = ()) -> bool:
    """Whether an AI answer says all of what the records say, and names nobody else.

    `people` are all the labels that a person can have.
    """
    if found is None:
        return True
    others = set(people) - set(found.only or ()) if found.only is not None else set()
    return (
        says_all(text, found.must_say)
        # A list squeezed into one paragraph is hard to read.
        and len(text.splitlines()) >= len(found.text.splitlines())
        and not any(mention(label).search(text) for label in others)
        # "One" is an ordinary word too, so it is not counted as a number.
        and not (found.exact and set(numbers_in(text)) - {"1"} - set(numbers_in(found.text)))
    )


CHECKED_RULE = (
    "CHECKED ANSWER, when given, is the complete and correct answer from the records. Say all of "
    "it in your own words, with every person and title in it, and never contradict it. "
    "When it has several lines, keep each one on its own line."
)


def checked(found: Found | None) -> str:
    return f"\n\nCHECKED ANSWER\n{found.text}" if found else ""
