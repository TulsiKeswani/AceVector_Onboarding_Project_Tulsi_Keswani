"""Comparing joiners fairly, and their photos. Both are for HR only."""

import base64
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select

from app.models import Photo
from app.models.enums import TaskParty, TaskStatus
from app.services.performance import effort, progress_of
from app.services.progress import due_date_for

JPEG = b"\xff\xd8\xff" + b"0" * 200


@pytest.fixture
def hr(browser):
    return browser("Meera Nair")


@pytest.fixture
def after(assignment, settings):
    """A joiner on a given day, who did every step due so far on time, except as told."""
    zone = ZoneInfo(settings.app_timezone)

    def make(day, name="Aarav Mehta", *, missed=(), late=()):
        person = assignment(name)
        today = settings.today()
        person.joining_date = today - timedelta(days=day - 1)
        for task in person.tasks:
            step = task.definition
            task.due_date = due_date_for(person.joining_date, step.due_day)
            finished = task.due_date + timedelta(days=step.key in late)
            is_done = step.due_day < day and step.key not in missed
            task.status = TaskStatus.COMPLETED if is_done else TaskStatus.NOT_STARTED
            noon = datetime.combine(finished, time(12), zone).astimezone(UTC)
            task.completed_at = noon if is_done else None
            task.submitted_at = task.link_requested_at = None
        return progress_of(person, today, zone)

    return make


def test_a_longer_good_record_beats_a_few_easy_days(after):
    early, later = after(8), after(60)
    assert early.score < later.score
    assert (early.late, later.late) == (0, 0)


def test_missing_or_late_work_lowers_the_score(after):
    good = after(40).score
    late = after(40, late={"job_training"}).score
    missed = after(40, missed={"job_training"}).score
    assert good > late > missed
    # Missing hard work costs more than missing something light.
    assert after(40, missed={"business_orientation"}).score > missed


def test_nobody_is_compared_in_the_first_days_or_before_joining(after):
    assert after(6).score is None
    assert after(7).score is not None
    assert after(-3).score is None


def test_other_people_never_lower_a_score(after, assignment, settings):
    good = after(40).score
    person = assignment("Aarav Mehta")
    for task in person.tasks:
        if task.definition.responsible != TaskParty.JOINER:
            task.status, task.completed_at = TaskStatus.NOT_STARTED, None
    zone = ZoneInfo(settings.app_timezone)
    assert progress_of(person, settings.today(), zone).score == good
    # Handed in on time but not checked yet is still their work done.
    checked = next(t for t in person.tasks if t.definition.key == "job_training")
    checked.status, checked.submitted_at = TaskStatus.SUBMITTED, checked.completed_at
    checked.completed_at = None
    found = progress_of(person, settings.today(), zone)
    assert (found.score, found.due) == (good, 0)


def test_checked_work_is_the_hardest(task):
    assert effort(task("Aarav Mehta", "job_training")) == 3
    assert effort(task("Aarav Mehta", "business_overview")) == 2
    for light in ("joining_documentation", "joining_essentials", "survey_30"):
        assert effort(task("Aarav Mehta", light)) == 1


def test_home_lists_everyone_with_the_least_progress_first(hr):
    people = hr.data("/hr/today")["progress"]
    assert len(people) == hr.data("/hr/today")["figures"]["joiners"]
    scores = [p["score"] for p in people]
    known = [s for s in scores if s is not None]
    assert scores == sorted(known) + [None] * (len(scores) - len(known))
    assert all(0 <= p["late"] <= p["due"] <= p["steps"] - p["done"] for p in people)


def test_the_comparison_is_for_hr_only(browser):
    for name in ("Rahul Verma", "Aarav Mehta"):
        assert browser(name).get("/api/hr/today").status_code == 403


def _path(hr, name="Aarav Mehta"):
    row = next(j for j in hr.data("/hr/joiners") if j["full_name"] == name)
    return f"/hr/joiners/{row['assignment_id']}/photo", row["photo_id"]


def _send(person, path, content=JPEG):
    return person.change(path, {"image": base64.b64encode(content).decode()})


def test_hr_adds_replaces_and_removes_a_photo(hr, session):
    path, photo_id = _path(hr)
    assert photo_id is None
    assert _send(hr, path).status_code == 200
    first = _path(hr)[1]
    shown = hr.get(f"/api/hr/photos/{first}")
    assert (shown.content, shown.headers["content-type"]) == (JPEG, "image/jpeg")
    assert shown.headers["x-content-type-options"] == "nosniff"
    assert first in {p["photo_id"] for p in hr.data("/hr/today")["progress"]}
    assert _send(hr, path, b"\x89PNG\r\n\x1a\n" + b"1" * 50).status_code == 200
    assert hr.get(f"/api/hr/photos/{first}").status_code == 404
    assert session.scalar(select(func.count()).select_from(Photo)) == 1
    assert hr.send_change("DELETE", path).status_code == 200
    assert hr.send_change("DELETE", path).status_code == 409
    assert session.scalar(select(func.count()).select_from(Photo)) == 0


def test_only_real_small_photos_from_hr_are_accepted(hr, browser):
    path, _ = _path(hr)
    for bad in (b"<svg onload=alert(1)></svg>", b"%PDF-1.7 " + b"0" * 50, JPEG + b"0" * 32768):
        assert _send(hr, path, bad).status_code == 422
    assert hr.change(path, {"image": "not base64 at all!"}).status_code == 422
    assert _send(hr, path).status_code == 200
    photo = _path(hr)[1]
    for name in ("Rahul Verma", "Aarav Mehta", None):
        person = browser(name)
        assert person.get(f"/api/hr/photos/{photo}").status_code in (401, 403)
        assert _send(person, path).status_code in (401, 403)
