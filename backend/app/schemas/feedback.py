from pydantic import BaseModel

from app.models.enums import BlockerTag


class ReasonOut(BaseModel):
    """Something that may lower the check-in scores."""

    theme: BlockerTag
    # Enough joiners chose it in their check-in. How many is never said.
    named: bool
    # Joiners who chose it in an answer that the reader may open.
    shared: int
    # Joiners whose plan shows it. Counted from work records, not from anyone's answers.
    joiners: int


class FeedbackInsightsOut(BaseModel):
    """What the latest check-ins teach, for everyone or for one manager's team."""

    joiners: int
    responses: int
    min_responses: int
    # None when too few people answered to show it safely.
    average: float | None
    # What joiners said comes first, then what affects the most of them.
    reasons: list[ReasonOut]
    # Written without a name. None for a manager, who is not shown them.
    comments: list[str] | None
