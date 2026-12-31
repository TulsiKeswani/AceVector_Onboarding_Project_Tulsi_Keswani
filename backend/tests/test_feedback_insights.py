"""Feedback has to be useful to the company without pointing at the person who gave it."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete

from app.models import PulseSurvey
from app.models.enums import AssignmentStatus, BlockerTag, SurveyVisibility
from app.seed import seed

UNNAMED = SurveyVisibility.ANONYMOUS
JOINERS = ("Aarav Mehta", "Priya Nair", "Rohan Gupta", "Sneha Iyer", "Kabir Malhotra")


@pytest.fixture
def say(session, assignment):
    """Starts without any check-in, then adds one at a time."""
    session.execute(delete(PulseSurvey))
    session.expire_all()
    start = datetime.now(UTC) - timedelta(days=1)
    sent = 0

    def add(name, comment=None, visibility=UNNAMED, day=7, **values):
        nonlocal sent
        sent += 1
        survey = PulseSurvey(
            checkpoint_day=day,
            rating=values.pop("rating", 3),
            comment=comment,
            visibility=visibility,
            created_at=start + timedelta(minutes=sent),
            **values,
        )
        joiner = assignment(name)
        joiner.surveys.append(survey)
        session.flush()
        session.expire(joiner)
        return survey

    return add


@pytest.fixture
def insights(browser):
    return lambda name="Meera Nair", part="hr": browser(name).data(f"/{part}/feedback-insights")


def test_comments_come_out_only_in_groups_of_three_people(say, insights):
    say("Aarav Mehta", "one")
    say("Priya Nair", "two")
    assert insights()["comments"] == []
    # The same person again does not make a third.
    say("Aarav Mehta", "one again", day=14)
    assert insights()["comments"] == []
    say("Rohan Gupta", "three")
    assert sorted(insights()["comments"]) == ["one", "one again", "three", "two"]
    # A new one on its own would show who has just answered.
    say("Sneha Iyer", "four")
    assert len(insights()["comments"]) == 4


def test_comments_carry_nothing_about_who_wrote_them(say, insights, assignment):
    for name in JOINERS[:3]:
        say(name, "It was hard", blocker_tag=BlockerTag.WORKLOAD)
    found = insights()
    assert found["comments"] == ["It was hard"] * 3
    text = json.dumps(found)
    for name in JOINERS[:3]:
        assert name not in text and str(assignment(name).id) not in text


def test_only_unnamed_comments_are_listed(say, insights):
    for name in JOINERS[:3]:
        say(name, "private", SurveyVisibility.PRIVATE)
        say(name, "confidential", SurveyVisibility.HR_CONFIDENTIAL, day=14)
        say(name, "shared", SurveyVisibility.SHARE_WITH_HR, day=30)
    assert insights()["comments"] == []


def test_removing_someone_does_not_show_which_comment_was_theirs(
    session, say, insights, assignment
):
    for name in JOINERS:
        say(name, f"by {name}")
    before = insights()["comments"]
    assignment("Aarav Mehta").status = AssignmentStatus.REMOVED
    session.flush()
    assert insights()["comments"] == before


def test_a_candidate_page_never_shows_an_unnamed_answer(say, browser, assignment):
    say("Sneha Iyer", "UNNAMED WORDS", rating=1, blocker_tag=BlockerTag.WORKLOAD)
    sneha = assignment("Sneha Iyer")
    pages = {
        "hr": browser("Meera Nair").data(f"/hr/joiners/{sneha.id}"),
        "manager": browser("Ananya Sharma").data(f"/manager/joiners/{sneha.id}"),
    }
    assert "UNNAMED WORDS" not in json.dumps(pages)
    answer = next(c for c in pages["hr"]["check_ins"] if c["checkpoint_day"] == 7)
    assert (answer["visibility"], answer["rating"], answer["blocker_tag"]) == (
        "anonymous",
        None,
        None,
    )
    # A low one makes no item about them, because that would tell HR what they chose.
    assert not browser("Meera Nair").data("/hr/escalations?confidential=true")


def test_shared_answers_are_counted_and_unnamed_ones_are_not(say, insights):
    say(
        "Aarav Mehta",
        visibility=SurveyVisibility.SHARE_WITH_HR,
        blocker_tag=BlockerTag.WORKLOAD,
    )
    say("Priya Nair", blocker_tag=BlockerTag.WORKLOAD)
    first = insights()["reasons"][0]
    assert (first["theme"], first["shared"], first["named"]) == ("workload", 1, False)


def test_a_manager_learns_from_their_own_team_only(say, insights):
    for name in JOINERS:
        say(name, "words", visibility=SurveyVisibility.SHARE_WITH_HR, rating=2)
    say("Sneha Iyer", "words", day=14)
    team = insights("Ananya Sharma", "manager")
    assert (team["joiners"], team["responses"]) == (2, 2)
    # Two people are too few for an average, and comments are for HR alone.
    assert (team["average"], team["comments"]) == (None, None)


def test_a_manager_is_not_shown_that_a_confidential_answer_exists(say, insights):
    before = insights("Ananya Sharma", "manager")
    say(
        "Sneha Iyer",
        "words",
        SurveyVisibility.HR_CONFIDENTIAL,
        blocker_tag=BlockerTag.WORKLOAD,
    )
    assert insights("Ananya Sharma", "manager") == before
    assert insights()["responses"] == 1


@pytest.mark.parametrize(
    ("name", "part"), [("Sneha Iyer", "hr"), ("Sneha Iyer", "manager"), ("Ananya Sharma", "hr")]
)
def test_others_cannot_open_it(browser, name, part):
    assert browser(name).get(f"/api/{part}/feedback-insights").status_code == 403


def test_sample_check_ins_from_before_get_shared_once(session, settings, assignment):
    sneha = assignment("Sneha Iyer")
    survey = sneha.surveys[0]
    words = survey.comment
    survey.visibility, survey.comment = SurveyVisibility.PRIVATE, None
    session.flush()
    seed(session, settings)
    assert (survey.visibility, survey.comment) == (UNNAMED, words)
    # A private answer that is not the sample one is left alone.
    survey.visibility, survey.rating = SurveyVisibility.PRIVATE, 5
    session.flush()
    seed(session, settings)
    assert survey.visibility == SurveyVisibility.PRIVATE
