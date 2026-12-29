"""Which stage of the 90-day plan a person is in."""

from types import SimpleNamespace

import pytest

from app.models.enums import Phase, TaskStatus
from app.services.journey import phase_by_date, phase_for

PRE, DURING, POST = Phase


def plan(*unfinished):
    """One finished step in every stage, and an open one in the stages named."""
    steps = [(phase, TaskStatus.COMPLETED) for phase in Phase]
    steps += [(phase, TaskStatus.NOT_STARTED) for phase in unfinished]
    return [
        SimpleNamespace(status=status, definition=SimpleNamespace(phase=phase))
        for phase, status in steps
    ]


@pytest.mark.parametrize(
    ("day", "unfinished", "stage"),
    [
        (4, [PRE, DURING, POST], PRE),  # Joined, but pre-boarding was never finished.
        (45, [PRE, DURING, POST], PRE),  # However late it is.
        (4, [DURING, POST], DURING),
        (37, [DURING, POST], DURING),
        (37, [POST], POST),
        (-3, [DURING, POST], PRE),  # Done early: the next stage still starts on its date.
        (12, [POST], DURING),
        (95, [], POST),  # Everything is done.
        (4, [POST, PRE], PRE),
    ],
)
def test_people_stay_in_a_stage_until_its_steps_are_done(day, unfinished, stage):
    assert phase_for(plan(*unfinished), day) == stage


def test_dates_say_where_someone_should_be():
    assert [phase_by_date(day) for day in (0, 1, 30, 31, 95)] == [PRE, DURING, DURING, POST, POST]


def test_a_step_waiting_for_review_is_not_done():
    steps = plan(DURING)
    steps[-1].status = TaskStatus.SUBMITTED
    assert phase_for(steps, 40) == DURING


def test_a_plan_without_steps_goes_by_date():
    assert [phase_for([], day) for day in (0, 1, 30, 31)] == [PRE, DURING, DURING, POST]
