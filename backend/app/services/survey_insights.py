"""Group survey averages that cannot be traced back to a person."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import mean

from app.models.enums import BlockerTag


@dataclass(frozen=True)
class SurveySummary:
    """None means there are too few answers to show safely."""

    overall: float | None
    by_department: dict[str, float | None]


@dataclass(frozen=True)
class Answer:
    rating: int
    # True when HR cannot read this answer by itself.
    private: bool = True
    # What the joiner chose under "Is anything in your way?". Their own words are never used.
    blocker: BlockerTag = BlockerTag.NONE


def summarise(answers: Mapping[str, Sequence[Answer]], min_cohort: int) -> SurveySummary:
    """Average one answer per person, always counting every rating, private ones included.

    A group is hidden when it is too small. It is also hidden when only one or two of its answers
    are private, because HR could work those out from the average and the answers it can read.
    If the hidden departments together are also too few, subtracting the visible ones from the
    overall figure would expose them, so every department is hidden.
    """

    def few(count: int) -> bool:
        return 0 < count < min_cohort

    def private(group: Sequence[Answer]) -> int:
        return sum(a.private for a in group)

    def hidden(group: Sequence[Answer]) -> bool:
        return len(group) < min_cohort or few(private(group))

    everyone = [a for group in answers.values() for a in group]
    left_over = [a for group in answers.values() if hidden(group) for a in group]
    departments_safe = not few(len(left_over)) and not few(private(left_over))

    def average(group: Sequence[Answer], allowed: bool) -> float | None:
        shown = allowed and not hidden(group)
        return round(mean(a.rating for a in group), 1) if shown else None

    return SurveySummary(
        overall=average(everyone, True),
        by_department={name: average(g, departments_safe) for name, g in answers.items()},
    )


def named_blockers(answers: Sequence[Answer], min_cohort: int) -> set[BlockerTag]:
    """The blockers that enough people chose, without a number.

    One is left out when only one or two of those who chose it answered in private, or when
    everyone who answered in private chose it. HR could then tell who said what.
    """
    private = sum(a.private for a in answers)
    found: set[BlockerTag] = set()
    for tag in BlockerTag:
        said = [a for a in answers if a.blocker == tag]
        hidden = sum(a.private for a in said)
        if (
            tag != BlockerTag.NONE
            and len(said) >= min_cohort
            and (hidden == 0 or min_cohort <= hidden < private)
        ):
            found.add(tag)
    return found
