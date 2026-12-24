import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

from app.schemas.common import RequestModel

Source = Literal["groq", "gemini", "fallback"]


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


class ExplanationOut(BaseModel):
    steps: list[str]
    source: Source
    degraded: bool = False
