"""Group survey averages that cannot be traced back to a person."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import mean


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
