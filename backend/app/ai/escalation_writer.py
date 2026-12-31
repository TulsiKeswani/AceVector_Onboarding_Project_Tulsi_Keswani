"""Words a message about late steps. Rules choose the reader and facts; HR edits and sends."""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime

from pydantic import BaseModel, ConfigDict

from app.ai.client import Label, Provider, generate
from app.ai.joiner_assistant import LINK
from app.ai.lookup import dates_in, is_whole, numbers_in, right_owners, says_all, without
from app.models import OnboardingAssignment
from app.models.enums import TaskParty
from app.schemas.hr import EscalationDraftOut
from app.services.escalations import check_recipient, waits_on, words_for

SYSTEM = """You write one short message from an HR team to {reader}.
Use only the FACTS. Never invent a fact, cause, number, date, link, promise or person.
{names} Every fact is about something the reader has to do.
Be kind and practical. Name every late step, with its title exactly as given, and ask the reader
to finish what is late this week.
The only deadline is "this week". Never name another day or time.
Never blame, threaten, punish, rank or compare anyone, and never mention scores or risk.
Never ask the reader to contact or remind anyone else.
Use at most 70 words, plain English, no greeting, signature or markdown.
{example}
Do not write F labels in the message. List the facts you used in "evidence"."""

_EXAMPLE = (
    'Example: "J1 is waiting on you for Team Plan. It was due on 3 May. '
    'Please finish it this week."'
)
_NAMES = (
    'Always say it is about J1. Write "J1" for the joiner and "you" for the reader. '
    'J1 is "they", never "it" or "he".'
)
_READER = {
    TaskParty.JOINER: (
        "a new joiner about their own late steps",
        'The reader is the joiner: write "you", and never use a name.',
    ),
    TaskParty.MANAGER: ("a hiring manager about a new joiner", _NAMES),
    TaskParty.BUDDY: ("the buddy of a new joiner", _NAMES),
}
_FOR_HR = {
    TaskParty.JOINER: "them",
    TaskParty.MANAGER: "their manager",
    TaskParty.BUDDY: "their buddy",
}
_PERSON = re.compile(r"\bJ\d{1,3}\b")
_HARSH = re.compile(
    r"\b(at risk|scores?|rating|rated|disciplinary|(?:final|formal|written) warning|penalt\w*|"
    r"terminat\w*|failure)\b",
    re.IGNORECASE,
)
_GUESSED_GENDER = re.compile(r"\b(he|she|his|her|hers|him)\b", re.IGNORECASE)
_LABEL = re.compile(r"\bF\d{1,3}\b")
# Normal words such as "soon" are fine, as HR reads every message. A made-up day is not.
MADE_UP_DAY = re.compile(
    r"\b(?:(?:by|before) today|tonight|tomorrow|(?:mon|tues|wednes|thurs|fri|satur|sun)day|"
    r"end of (?:the )?day)\b",
    re.IGNORECASE,
)
_LIST = re.compile(r"\b1\. .*\b2\. ", re.DOTALL)
_GREETING = re.compile(r"^\s*(?:hi|hello|dear|welcome)\b[^,.!:]{0,20}[,.!:]\s*", re.IGNORECASE)
_SAYS_LATE = re.compile(r"\b(?:late|overdue|(?:was|were) due|waiting|pending)\b", re.IGNORECASE)
MAX_FACTS = 8


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str
    evidence: list[Label]


@dataclass(frozen=True)
class EscalationFacts:
    """Plain copies, so no database connection is held while waiting for the AI."""

    joiner_name: str
    send_to: TaskParty
    facts: dict[str, str]
    reason: str
    message: str
    # Titles of the late steps. A message names them all.
    steps: tuple[str, ...] = ()


def gather(assignment: OnboardingAssignment, send_to: TaskParty, today: date) -> EscalationFacts:
    """Only what waits on the reader, so the message cannot ask them for anyone else's work."""
    check_recipient(assignment, send_to, today)
    late = waits_on(assignment, send_to, today)
    reason, message = words_for(assignment, late, send_to)
    facts = [
        f"{t.definition.title}{' (mandatory)' if t.definition.is_compliance else ''} was due on "
        f"{t.due_date:%d %B} and is waiting on you."
        for t in late[:MAX_FACTS]
    ]
    if assignment.buddy_id is None and send_to == TaskParty.MANAGER:
        facts.append("J1 has no buddy yet. The manager chooses one.")
    if not facts:
        facts.append("J1 has no late step. HR would like a short update on how J1 is doing.")
    return EscalationFacts(
        joiner_name=assignment.employee.full_name,
        send_to=send_to,
        facts={f"F{n}": text for n, text in enumerate(facts, start=1)},
        reason=reason,
        message=message,
        steps=tuple(t.definition.title for t in late[:MAX_FACTS]),
    )


def _message(draft: Draft) -> str:
    """Without a greeting: some readers would get two."""
    text = _GREETING.sub("", draft.message).strip()
    return text[:1].upper() + text[1:]


def _to_fix(draft: Draft, known: EscalationFacts, prompt: str) -> str:
    """What HR could not send as it is, in words the AI can act on. Empty when all is well."""
    text = _message(draft)
    around = without(text, known.steps)
    to_joiner = known.send_to == TaskParty.JOINER
    checks = [
        (not is_whole(text), "End with a complete sentence."),
        (len(text) > 800, "Make it shorter, at most 70 words."),
        (bool(LINK.search(text)), "Leave out links."),
        (bool(_HARSH.search(around)), "Leave out words about risk, scores, failure or penalties."),
        (bool(_GUESSED_GENDER.search(around)), 'Say "they" and "their", never "he" or "she".'),
        (bool(_LABEL.search(around)), "Leave out the F labels."),
        (bool(_LIST.search(around)), "Write sentences, not a numbered list."),
        (
            bool(MADE_UP_DAY.search(around))
            or not set(numbers_in(text)) - {"1"} <= set(numbers_in(prompt))
            or not dates_in(text) <= dates_in(prompt),
            'Use only days, dates and numbers from the FACTS. The only deadline is "this week".',
        ),
        (
            not says_all(text, known.steps),
            f"Name every step exactly as given: {'; '.join(known.steps)}.",
        ),
        (bool(known.steps) and not _SAYS_LATE.search(text), "Say that the steps are late."),
        # With nothing late, there is nothing to tell the reader about themselves.
        (
            not known.steps and bool(re.search(r"\byou (?:are|have)\b", text, re.IGNORECASE)),
            "Nothing is late. Only ask for a short update.",
        ),
        # A manager or buddy may look after several joiners, so the message says which one.
        (
            set(_PERSON.findall(text)) != (set() if to_joiner else {"J1"}),
            'Write "you" and no name.' if to_joiner else "Say that it is about J1.",
        ),
        (
            not right_owners(text, dict.fromkeys(known.steps, [known.send_to]), known.send_to),
            "The late steps wait on the reader, and on nobody else.",
        ),
        (
            not draft.evidence or not set(draft.evidence) <= known.facts.keys(),
            'List the labels of the facts you used in "evidence".',
        ),
    ]
    return " ".join(words for wrong, words in checks if wrong)


def write(known: EscalationFacts, providers: list[Provider]) -> EscalationDraftOut:
    def named(text: str) -> str:
        return _PERSON.sub(known.joiner_name, text)

    def fact(text: str) -> str:
        """HR reads the evidence, so "you" becomes the reader."""
        return named(text).replace("waiting on you", f"waiting on {_FOR_HR[known.send_to]}")

    now = datetime.now(UTC)
    prompt = "FACTS\n" + "\n".join(f"{k}: {v}" for k, v in known.facts.items())
    reader, names = _READER[known.send_to]
    example = _EXAMPLE
    if known.send_to == TaskParty.JOINER:
        example = example.replace(
            "J1 is waiting on you for Team Plan", "Your step Team Plan is late"
        )
    result = generate(
        providers,
        SYSTEM.format(reader=reader, names=names, example=example),
        prompt,
        Draft,
        lambda draft: not _to_fix(draft, known, prompt),
        {"evidence": list(known.facts)},
        to_fix=lambda draft: _to_fix(draft, known, prompt),
    )
    if result is not None:
        draft, source = result
        return EscalationDraftOut(
            reason=known.reason,
            message=named(_message(draft)),
            evidence=[fact(known.facts[x]) for x in dict.fromkeys(draft.evidence)],
            source=source,
            degraded=False,
            generated_at=now,
        )
    return EscalationDraftOut(
        reason=known.reason,
        message=known.message,
        evidence=[fact(text) for text in known.facts.values()],
        source="fallback",
        degraded=True,
        generated_at=now,
    )
