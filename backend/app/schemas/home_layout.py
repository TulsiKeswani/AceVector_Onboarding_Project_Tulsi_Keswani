"""How an HR person arranged their Home page. It holds no data about anyone."""

from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import RequestModel


class HomeCard(StrEnum):
    BRIEF = "brief"
    NUMBERS = "numbers"
    NEEDS = "needs"
    BEHIND = "behind"
    WEEK = "week"
    STAGES = "stages"
    FEELINGS = "feelings"


class HomeNumber(StrEnum):
    ON_TRACK = "on_track"
    TRAINING = "training"
    SESSIONS = "sessions"
    LATE_STEPS = "late_steps"
    FINISHED_TODAY = "finished_today"
    JOINERS = "joiners"


class CardChoice(RequestModel):
    name: HomeCard
    shown: bool


class HomeLayout(RequestModel):
    # In the order of the page. Cards that are left out keep their usual place.
    cards: Annotated[list[CardChoice], Field(min_length=1, max_length=len(HomeCard))]
    numbers: Annotated[list[HomeNumber], Field(min_length=4, max_length=4)]

    @model_validator(mode="after")
    def makes_sense(self) -> Self:
        names = [card.name for card in self.cards]
        if len(set(names)) < len(names) or len(set(self.numbers)) < len(self.numbers):
            raise ValueError("Everything can be chosen only once.")
        if not any(card.shown for card in self.cards):
            raise ValueError("Keep at least one card.")
        return self


class HomeLayoutOut(BaseModel):
    # Empty while the person uses the usual page.
    layout: HomeLayout | None
