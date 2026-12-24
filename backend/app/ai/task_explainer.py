"""Turns a task into simple steps, using only its template text."""

import re
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict

from app.ai.client import Provider, generate
from app.models import TemplateTask
from app.models.enums import TaskParty
from app.schemas.assistant import Source

SYSTEM = """Explain an onboarding task to someone new to working life, as 2 to 5 short steps.
Use only the TASK and DOCUMENT provided. Never invent a policy, link, tool, date or person.
Never add an activity they do not mention, such as a video, quiz, form, certificate or meeting.
If there is little to say, give only 2 steps.
Each step is one plain sentence of at most 25 words, without numbering or markdown.
Explain any technical term the first time it appears."""

_OWNER = {
    TaskParty.JOINER: "the new employee",
    TaskParty.MANAGER: "their manager",
    TaskParty.BUDDY: "their buddy",
    TaskParty.HR: "the HR team",
    TaskParty.IT: "IT support",
}


# Things a model tends to make up. A step may name one only if the task or document does.
_CHECKED_THINGS = set(
    """app assessment call certificate checklist course email exam form lunch meeting module
    portal presentation questionnaire quiz recording session signature slide survey test
    video webinar website workshop""".split()
)


class StepsDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    steps: list[str]


@dataclass(frozen=True)
class TaskFacts:
    title: str
    summary: str
    document_title: str | None
    document: str | None
    owner: TaskParty
    requires_review: bool
    needs_link: bool

    @classmethod
    def from_definition(cls, definition: TemplateTask) -> "TaskFacts":
        resource = definition.resource
        return cls(
            title=definition.title,
            summary=definition.summary,
            document_title=resource.title if resource else None,
            document=resource.content if resource else None,
            owner=definition.responsible,
            requires_review=definition.requires_review,
            needs_link=definition.is_dynamic_slot,
        )


def _things(text: str) -> set[str]:
    words = {w.removesuffix("s") for w in re.findall(r"[a-z]+", text.lower())}
    return words & _CHECKED_THINGS


def _usable(draft: StepsDraft, material: str) -> bool:
    return (
        2 <= len(draft.steps) <= 5
        and all(s.strip() and len(s) <= 300 and "http" not in s.lower() for s in draft.steps)
        and _things(" ".join(draft.steps)) <= _things(material)
    )


def steps_by_rules(task: TaskFacts) -> list[str]:
    if task.owner != TaskParty.JOINER:
        return [task.summary, f"This step belongs to {_OWNER[task.owner]}, so you can wait for it."]
    steps = [task.summary]
    if task.document_title:
        steps.append(f"Read “{task.document_title}” in this task.")
    if task.needs_link:
        steps.append("Open the link your manager adds, or request it if it is missing.")
    steps.append(
        "Send it for review when you finish." if task.requires_review else "Mark it complete."
    )
    return steps


def explain(task: TaskFacts, providers: list[Provider]) -> tuple[list[str], Source]:
    prompt = f"TASK\n{task.title}. {task.summary}\nDone by: {_OWNER[task.owner]}."
    if task.requires_review:
        prompt += " It is sent for review when finished."
    if task.document:
        prompt += f"\n\nDOCUMENT\n{task.document_title}. {task.document}"
    result = generate(providers, SYSTEM, prompt, StepsDraft, lambda d: _usable(d, prompt), {})
    if result is None:
        return steps_by_rules(task), "fallback"
    draft, source = result
    return [s.strip() for s in draft.steps], source
