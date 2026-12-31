"""One email a day, only when HR wants it, only about what waits on the reader."""

from datetime import date, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from app.core.settings import Settings
from app.daily_jobs import DailyJobs
from app.email.client import Mailer
from app.models import CompanySettings, User
from app.models.enums import TaskParty, TaskStatus
from app.services import reminders
from tests.test_papers import hr  # noqa: F401

# The sample joiners start from the real day, so by next Monday they all have something late.
MONDAY = date.today() + timedelta(days=7 - date.today().weekday())
SATURDAY = MONDAY + timedelta(days=5)


@pytest.fixture
def post(session, settings, monkeypatch):
    """Sends today's emails to a pretend service, which answers each with the next status."""

    def go(day=MONDAY, answers=(), on=True, **changes):
        monkeypatch.setattr(Settings, "today", lambda self: day)
        session.scalars(select(CompanySettings)).one().daily_emails = on
        session.commit()
        sent, statuses = [], iter(answers)

        def reply(request):
            status = next(statuses, 201)
            if status == 201:
                sent.append(request.read().decode())
            return httpx.Response(status)

        keys = {
            "brevo_api_key": "key",
            "brevo_base_url": "https://mail.example.com",
            "email_from": "hr@example.com",
            "email_from_name": "HR",
            "website_url": "https://portal.example.com",
        }
        config = type(settings)(**(settings.model_dump() | keys | changes))
        http = httpx.Client(transport=httpx.MockTransport(reply))
        try:
            reminders.send_all(session, Mailer(http, config), config)
        except ConnectionError:
            sent.append("stopped")
        return sent

    return go


def test_nothing_is_sent_until_hr_turns_it_on_or_on_a_weekend(post):
    assert post(on=False) == []
    assert post(day=SATURDAY) == []


def test_everyone_gets_at_most_one_email_a_day(post, session):
    first = post()
    assert first
    receivers = [mail.split('"to":[{"email":"')[1].split('"')[0] for mail in first]
    assert len(receivers) == len(set(receivers))
    assert post() == []
    assert len(post(day=MONDAY + timedelta(days=1))) == len(first)


def test_it_names_only_steps_that_wait_on_the_reader(session, settings, assignment):
    person = assignment("Sneha Iyer")
    today = settings.today()
    for task in person.tasks:
        task.due_date = today + timedelta(days=9)
        task.link_requested_at = None
        if task.status == TaskStatus.SUBMITTED:
            task.status, task.submitted_at = TaskStatus.IN_PROGRESS, None
    late = next(
        t
        for t in person.tasks
        if t.definition.responsible == TaskParty.JOINER
        and not t.definition.needs_session
        and not t.definition.materials
    )
    late.status, late.completed_at, late.due_date = TaskStatus.NOT_STARTED, None, today
    session.commit()
    waiting = reminders.waiting_now(session, today)
    assert waiting[person.employee] == [late.definition.title]
    assert not any("Sneha" in text for text in waiting.get(person.manager, []))


def test_someone_without_a_password_or_access_gets_nothing(session, settings, assignment):
    today = settings.today() + timedelta(days=30)
    person = assignment("Sneha Iyer").employee
    assert person in reminders.waiting_now(session, today)
    person.password_hash = None
    session.commit()
    assert person not in reminders.waiting_now(session, today)


def test_when_the_service_is_down_the_rest_waits_for_the_next_try(post):
    everyone = len(post(day=MONDAY))
    tomorrow = MONDAY + timedelta(days=1)
    first = post(day=tomorrow, answers=[201, 429])
    assert first[-1] == "stopped" and len(first) == 2
    assert len(post(day=tomorrow)) == everyone - 1


def test_the_open_demo_emails_only_listed_addresses(post, session):
    one = session.scalars(select(User).where(User.full_name == "Meera Nair")).one()
    assert post(demo_sign_in=True, email_allowed_recipients="") == []
    listed = post(demo_sign_in=True, email_allowed_recipients=one.email)
    assert len(listed) == 1 and one.email in listed[0]


def test_only_hr_with_a_password_turns_it_on(browser, hr, session):  # noqa: F811
    assert browser("Meera Nair").change("/hr/settings/emails", {"on": True}).status_code == 403
    assert not hr.data("/hr/settings")["daily_emails"]
    assert hr.change("/hr/settings/emails", {"on": True}).status_code == 200
    assert hr.data("/hr/settings")["daily_emails"]


def test_the_daily_work_runs_once_after_nine_and_is_tried_again_after_a_problem(settings):
    done, problems = [], [OSError(), None]

    def work(_):
        done.append(1)
        problem = problems.pop(0) if problems else None
        if problem:
            raise problem

    jobs = DailyJobs(settings, work)
    jobs.check(datetime(2026, 6, 1, 8, 59))
    assert done == []
    for hour in (9, 10, 11, 12):
        jobs.check(datetime(2026, 6, 1, hour))
    assert len(done) == 2
    jobs.check(datetime(2026, 6, 2, 9))
    assert len(done) == 3
