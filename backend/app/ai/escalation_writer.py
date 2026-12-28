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
The only deadline is "this week". Never say when J1 joins or starts, or what will happen after.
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
_NOT_ALLOWED = re.compile(
    r"\b(he|she|his|her|him|at risk|scores?|rating|rated|disciplinary|warning|penalt\w*|"
    r"terminat\w*|fail(?:ed|ure)?|F\d{1,3})\b",
    re.IGNORECASE,
)
# Models like to add a deadline, a start date or a promise. Titles are taken out before looking.
_INVENTED = re.compile(
    r"\b(?:today|tonight|tomorrow|(?:mon|tues|wednes|thurs|fri|satur|sun)day|end of (?:the )?day|"
    r"join(?:s|ing)?|start(?:s|ing)?|soon|on time)\b"
    r"|\b1\. .*\b2\. ",
    re.IGNORECASE | re.DOTALL,
)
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


def _usable(draft: Draft, known: EscalationFacts, prompt: str) -> bool:
    text = _message(draft)
    return (
        is_whole(text)
        and len(text) <= 800
        and not LINK.search(text)
        and not _NOT_ALLOWED.search(text)
        and not _INVENTED.search(without(text, known.steps))
        and (not known.steps or bool(_SAYS_LATE.search(text)))
        # With nothing late, there is nothing to tell the reader about themselves.
        and (bool(known.steps) or not re.search(r"\byou (?:are|have)\b", text, re.IGNORECASE))
        and bool(draft.evidence)
        and set(draft.evidence) <= known.facts.keys()
        # A manager or buddy may look after several joiners, so the message says which one.
        and set(_PERSON.findall(text)) == (set() if known.send_to == TaskParty.JOINER else {"J1"})
        and says_all(text, known.steps)
        and set(numbers_in(text)) - {"1"} <= set(numbers_in(prompt))
        and dates_in(text) <= dates_in(prompt)
        and right_owners(text, dict.fromkeys(known.steps, [known.send_to]), known.send_to)
    )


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
        lambda draft: _usable(draft, known, prompt),
        {"evidence": list(known.facts)},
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
