from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.core.settings import Settings
from app.models.enums import AlertStatus, BlockerTag, ReadinessBand, SurveyVisibility, TaskParty
from app.services.alerts import sync_alert
from app.services.progress import current_day, due_date_for, is_overdue, waiting_on
from app.services.risk import Readiness, Signal, SignalCode, assess, for_hr
from app.services.survey_insights import Answer, named_blockers, summarise

NOW = datetime.now(UTC)


def test_day_numbering_has_no_day_zero():
    joined = date(2026, 1, 12)
    assert due_date_for(joined, 1) == joined
    assert due_date_for(joined, -1) == date(2026, 1, 11)
    for day in (-10, -1, 1, 30, 90):
        assert current_day(joined, due_date_for(joined, day)) == day


def test_delay_is_attributed_to_whoever_must_act(task, settings):
    shadowing = task("Aarav Mehta", "role_shadowing")
    assert is_overdue(shadowing, settings.today())
    assert waiting_on(shadowing) == TaskParty.MANAGER
    assert waiting_on(task("Priya Nair", "role_shadowing")) == TaskParty.MANAGER
    assert waiting_on(task("Sneha Iyer", "workspace_setup")) == TaskParty.IT
    assert waiting_on(task("Rohan Gupta", "joining_documentation")) is None


def _codes(readiness):
    return {s.code for s in readiness.signals}


def _with_shared_answer(assignment):
    a = assignment("Sneha Iyer")
    a.surveys[0].visibility = SurveyVisibility.SHARE_WITH_HR
    return a


def test_a_private_check_in_never_counts(assignment, settings):
    a = assignment("Sneha Iyer")
    result = assess(a.tasks, a.surveys, NOW, settings.app_timezone)
    assert result == assess(a.tasks, [], NOW, settings.app_timezone)


def test_sneha_signals_are_explained(assignment, settings):
    a = _with_shared_answer(assignment)
    result = assess(a.tasks, a.surveys, NOW, settings.app_timezone)
    assert _codes(result) == {
        SignalCode.COMPLIANCE_OVERDUE,
        SignalCode.JOINER_OVERDUE,
        SignalCode.OTHERS_OVERDUE,
        SignalCode.PULSE_LOW,
    }
    assert result.score == 100 - 25 - 8 - 15 - 25
    assert all(s.evidence_ids for s in result.signals)


def test_hr_view_hides_score_and_survey(assignment, settings):
    a = _with_shared_answer(assignment)
    view = for_hr(assess(a.tasks, a.surveys, NOW, settings.app_timezone))
    assert SignalCode.SUPPORT_SUGGESTED in _codes(view)
    exposed = str(asdict(view))
    for secret in ("pulse_low", "2/5", "score", "penalty", str(a.surveys[0].id)):
        assert secret not in exposed


def test_negative_day_30_feedback_raises_risk(assignment, settings):
    a = assignment("Aarav Mehta")
    a.surveys[-1].rating = 1
    result = assess(a.tasks, a.surveys, NOW, settings.app_timezone)
    assert (result.score, result.band) == (65, ReadinessBand.AT_RISK)


def _answers(**groups):
    return {name: [Answer(r) for r in ratings] for name, ratings in groups.items()}


def test_small_groups_are_hidden():
    result = summarise(_answers(A=[5, 4, 3], B=[2, 2, 2], C=[1, 1, 4]), 3)
    assert result.by_department == {"A": 4.0, "B": 2.0, "C": 2.0}
    # B could be found by subtracting A from the overall average.
    result = summarise(_answers(A=[5, 4, 3], B=[1]), 3)
    assert result.overall == 3.2
    assert result.by_department == {"A": None, "B": None}
    assert summarise(_answers(A=[5, 4, 3], B=[1, 2], C=[3]), 3).by_department["A"] == 4.0
    assert summarise(_answers(A=[5, 1]), 3).overall is None


def test_an_average_cannot_give_away_the_last_private_answer():
    known = [Answer(5, private=False), Answer(4, private=False)]
    assert summarise({"A": [*known, Answer(1)]}, 3).overall is None
    assert summarise({"A": [*known, Answer(3, private=False)]}, 3).overall == 4.0
    assert summarise({"A": [*known, Answer(1), Answer(1), Answer(1)]}, 3).overall == 2.4


def test_a_blocker_is_named_only_when_nobody_can_be_worked_out():
    def said(private, open_=0, others=0):
        answers = [Answer(2, True, BlockerTag.WORKLOAD)] * private
        answers += [Answer(2, False, BlockerTag.WORKLOAD)] * open_ + [Answer(4)] * others
        return named_blockers(answers, 3)

    assert said(private=3, others=1) == {BlockerTag.WORKLOAD}
    assert said(private=0, open_=3) == {BlockerTag.WORKLOAD}
    assert said(private=2, others=5) == set()
    # HR can read two of the three, so it would know the last one.
    assert said(private=1, open_=2, others=5) == set()
    # Everyone who answered in private said it, so it would tell HR about each of them.
    assert said(private=3) == set()


def _risk(*codes):
    return Readiness(ReadinessBand.AT_RISK, 60, tuple(Signal(c, 10, "x") for c in codes))


def test_one_alert_per_joiner_and_quiet_after_resolution(session, assignment):
    a = assignment("Kabir Malhotra")
    first = sync_alert(session, a, _risk(SignalCode.PULSE_LOW), NOW)
    assert sync_alert(session, a, _risk(SignalCode.REWORK), NOW) is first

    first.status, first.resolved_at = AlertStatus.RESOLVED, NOW
    session.flush()
    later = NOW + timedelta(days=1)
    assert sync_alert(session, a, _risk(SignalCode.REWORK), later) is None
    assert sync_alert(session, a, _risk(SignalCode.COMPLIANCE_OVERDUE), later) is not None


def test_same_signal_returns_after_quiet_period(session, assignment):
    a = assignment("Kabir Malhotra")
    first = sync_alert(session, a, _risk(SignalCode.REWORK), NOW)
    first.status, first.resolved_at = AlertStatus.RESOLVED, NOW
    session.flush()
    assert sync_alert(session, a, _risk(SignalCode.REWORK), NOW + timedelta(days=8)) is not None


def test_bad_configuration_stops_startup(monkeypatch):
    good = "postgresql+psycopg://u@localhost/db"
    for changes in (
        {"database_url": "sqlite://"},
        {"app_timezone": "Mars/Base"},
        {"survey_min_cohort": 1},
    ):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, **({"database_url": good} | changes))
    monkeypatch.delenv("DATABASE_URL")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
