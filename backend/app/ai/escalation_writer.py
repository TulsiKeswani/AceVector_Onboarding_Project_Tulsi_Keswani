"""Words a message about late steps. Rules choose the reader and facts; HR edits and sends."""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime

from pydantic import BaseModel, ConfigDict

from app.ai.client import Label, Provider, generate
from app.ai.joiner_assistant import LINK
from app.models import OnboardingAssignment
from app.models.enums import TaskParty
from app.schemas.hr import EscalationDraftOut
from app.services.escalations import check_recipient, waits_on, words_for

SYSTEM = """You write one short message from an HR team to {reader}.
Use only the FACTS. Never invent a fact, cause, number, date, link, promise or person.
{names} Every fact is about something the reader has to do.
Be kind and practical. Say what is late, then ask for one next step this week.
Never blame, threaten, punish, rank or compare anyone, and never mention scores or risk.
Never ask the reader to contact or remind anyone else.
Use at most 70 words, plain English, no greeting, signature or markdown.
Do not write F labels in the message. List the facts you used in "evidence"."""

_NAMES = 'Write "J1" for the joiner and "you" for the reader. J1 is "they", never "it" or "he".'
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
_NUMBER = re.compile(r"\d+")
_NOT_ALLOWED = re.compile(
    r"\b(he|she|his|her|him|at risk|scores?|rating|rated|disciplinary|warning|penalt\w*|"
    r"terminat\w*|fail(?:ed|ure)?|F\d{1,3})\b",
    re.IGNORECASE,
)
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
    return EscalationFacts(
        joiner_name=assignment.employee.full_name,
        send_to=send_to,
        facts={f"F{n}": text for n, text in enumerate(facts, start=1)},
        reason=reason,
        message=message,
    )


def _usable(draft: Draft, known: EscalationFacts, prompt: str) -> bool:
    text = draft.message
    return (
        bool(text.strip())
        and len(text) <= 800
        and not LINK.search(text)
        and not _NOT_ALLOWED.search(text)
        and bool(draft.evidence)
        and set(draft.evidence) <= known.facts.keys()
        and set(_PERSON.findall(text)) <= (set() if known.send_to == TaskParty.JOINER else {"J1"})
        and set(_NUMBER.findall(_PERSON.sub("", text))) <= set(_NUMBER.findall(prompt))
    )


def write(known: EscalationFacts, providers: list[Provider]) -> EscalationDraftOut:
    def named(text: str) -> str:
        return _PERSON.sub(known.joiner_name, text)

    def fact(text: str) -> str:
        """HR reads the evidence, so "you" becomes the reader."""
        return named(text).replace("waiting on you", f"waiting on {_FOR_HR[known.send_to]}")

    now = datetime.now(UTC)
    if known.facts:
        prompt = "FACTS\n" + "\n".join(f"{k}: {v}" for k, v in known.facts.items())
        reader, names = _READER[known.send_to]
        result = generate(
            providers,
            SYSTEM.format(reader=reader, names=names),
            prompt,
            Draft,
            lambda draft: _usable(draft, known, prompt),
            {"evidence": list(known.facts)},
        )
        if result is not None:
            draft, source = result
            return EscalationDraftOut(
                reason=known.reason,
                message=named(draft.message).strip(),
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
