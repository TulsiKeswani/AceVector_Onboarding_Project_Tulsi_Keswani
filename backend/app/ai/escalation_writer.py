"""Words an escalation to a manager. Rules choose the facts; HR reviews, edits and sends."""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime

from pydantic import BaseModel, ConfigDict

from app.ai.client import Label, Provider, generate
from app.ai.joiner_assistant import LINK
from app.models import OnboardingAssignment
from app.models.enums import TaskParty
from app.schemas.hr import EscalationDraftOut
from app.services.escalations import late_steps, words_for
from app.services.progress import waiting_on

SYSTEM = """You write one short message from an HR team to a hiring manager about a new joiner.
Use only the FACTS. Never invent a fact, cause, number, date, link, promise or person.
Write "J1" for the joiner and "you" for the manager. J1 is "they", never "it", "he" or "she".
Be kind and practical. Say what is late and who it is waiting on, then ask for one next step this
week. Never blame, threaten, punish, rank or compare anyone, and never mention scores or risk.
Use at most 70 words, plain English, no greeting, signature or markdown.
Do not write F labels in the message. List the facts you used in "evidence"."""

_OWNER = {
    TaskParty.JOINER: "J1",
    TaskParty.MANAGER: "you, the manager",
    TaskParty.BUDDY: "J1's buddy",
    TaskParty.HR: "the HR team",
    TaskParty.IT: "IT support",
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
    facts: dict[str, str]
    reason: str
    message: str


def gather(assignment: OnboardingAssignment, today: date) -> EscalationFacts:
    late = late_steps(assignment, today)
    reason, message = words_for(assignment, late)
    facts = [
        f"{t.definition.title}{' (mandatory)' if t.definition.is_compliance else ''} was due on "
        f"{t.due_date:%d %B} and is waiting on {_OWNER[owner]}."
        for t in late[:MAX_FACTS]
        if (owner := waiting_on(t))
    ]
    if assignment.buddy_id is None:
        facts.append("J1 has no buddy yet. The manager chooses one.")
    return EscalationFacts(
        joiner_name=assignment.employee.full_name,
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
        and set(_PERSON.findall(text)) <= {"J1"}
        and set(_NUMBER.findall(_PERSON.sub("", text))) <= set(_NUMBER.findall(prompt))
    )


def write(known: EscalationFacts, providers: list[Provider]) -> EscalationDraftOut:
    def named(text: str) -> str:
        return _PERSON.sub(known.joiner_name, text)

    now = datetime.now(UTC)
    if known.facts:
        prompt = "FACTS\n" + "\n".join(f"{k}: {v}" for k, v in known.facts.items())
        result = generate(
            providers,
            SYSTEM,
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
                evidence=[named(known.facts[x]) for x in dict.fromkeys(draft.evidence)],
                source=source,
                degraded=False,
                generated_at=now,
            )
    return EscalationDraftOut(
        reason=known.reason,
        message=known.message,
        evidence=[named(text) for text in known.facts.values()],
        source="fallback",
        degraded=True,
        generated_at=now,
    )
