import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

from app.schemas.common import RequestModel

Source = Literal["groq", "gemini", "fallback"]
# "company" is text written by a person, not by AI.
GuideSource = Literal["company", "groq", "gemini", "fallback"]


class QuestionIn(RequestModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]


class CitationOut(BaseModel):
    kind: Literal["task", "resource"]
    id: uuid.UUID
    title: str


class SuggestedTaskOut(BaseModel):
    id: uuid.UUID
    title: str


class AnswerOut(BaseModel):
    answer: str
    citations: list[CitationOut]
    suggested_tasks: list[SuggestedTaskOut]
    confidence_band: Literal["low", "medium", "high"]
    source: Source
    degraded: bool
    # The assistant only suggests. People always take the action themselves.
    requires_human_approval: Literal[True] = True


class GuideStep(RequestModel):
    do: str
    how: str


class GuideWord(RequestModel):
    word: str
    meaning: str


class TaskGuide(RequestModel):
    """Everything a beginner needs to do one task."""

    about: str
    steps: list[GuideStep]
    words: list[GuideWord]
    # Something ready to copy. Both are empty when the task needs none.
    example_title: str
    example_text: str
    done: str


class GuideOut(TaskGuide):
    source: GuideSource
    degraded: bool = False
