"""Group survey averages that cannot be traced back to a person."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import mean


@dataclass(frozen=True)
class SurveySummary:
    """None means there are too few answers to show safely."""

    overall: float | None
    by_department: dict[str, float | None]


def summarise(ratings: Mapping[str, Sequence[int]], min_cohort: int) -> SurveySummary:
    """Average one checkpoint's ratings (one per person), hiding groups that are too small.

    If the hidden departments together are also too small, subtracting the visible ones from the
    overall figure would expose them, so every department is hidden.
    """
    everyone = [r for group in ratings.values() for r in group]
    hidden = sum(len(group) for group in ratings.values() if len(group) < min_cohort)
    departments_safe = hidden == 0 or hidden >= min_cohort

    def average(group: Sequence[int], allowed: bool) -> float | None:
        return round(mean(group), 1) if allowed and len(group) >= min_cohort else None

    return SurveySummary(
        overall=average(everyone, True),
        by_department={name: average(g, departments_safe) for name, g in ratings.items()},
    )
