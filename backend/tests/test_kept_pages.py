"""HR's pages are kept until something changes, and never show one person's page to another."""

import threading
from datetime import timedelta

import pytest
from sqlalchemy import event, select, update

from app.core.access import Actor
from app.core.database import get_engine
from app.models import TaskInstance, User
from app.services import audit, kept_pages
from app.services.kept_pages import KeptPages


@pytest.fixture
def people(session):
    def find(name):
        return Actor.from_user(session.scalars(select(User).where(User.full_name == name)).one())

    return find("Meera Nair"), find("Ananya Sharma")


@pytest.fixture
def look(session, settings, people):
    pages, built = KeptPages(), []

    def go(actor=people[0], joiners=5, name="overview"):
        def build():
            built.append(actor)
            return len(built), joiners

        return pages.get(name, session, actor, settings, build)

    return go


def _changed_by(session, actor):
    audit.record(session, actor, "task", actor.id, "start")
    session.flush()


def test_a_page_is_kept_until_anyone_changes_something(look, session, people):
    assert (look(), look()) == (1, 1)
    _changed_by(session, people[1])
    assert (look(), look()) == (2, 2)


def test_each_person_and_page_has_its_own(look, people):
    assert (look(), look(people[1]), look(name="work")) == (1, 2, 3)
    assert (look(), look(people[1]), look(name="work")) == (1, 2, 3)


def test_in_a_big_company_only_other_peoples_changes_may_wait(look, session, people, monkeypatch):
    assert look(joiners=1000) == 1
    _changed_by(session, people[1])
    assert look(joiners=1000) == 1
    monkeypatch.setattr(kept_pages, "SHORT_WAIT_SECONDS", 0)
    assert look(joiners=1000) == 2
    monkeypatch.undo()
    _changed_by(session, people[0])
    assert look(joiners=1000) == 3


def test_a_new_day_or_a_long_time_makes_it_new(look, settings, monkeypatch):
    assert look() == 1
    tomorrow = settings.today() + timedelta(days=1)
    monkeypatch.setattr(type(settings), "today", lambda self: tomorrow)
    assert look() == 2
    monkeypatch.setattr(kept_pages, "FRESH_FOR_SECONDS", 0)
    assert look() == 3


def test_a_page_that_failed_is_not_kept(session, settings, people):
    pages = KeptPages()

    def fail():
        raise OSError

    with pytest.raises(OSError):
        pages.get("work", session, people[0], settings, fail)
    assert pages.get("work", session, people[0], settings, lambda: ("fine", 1)) == "fine"


def test_requests_at_the_same_time_share_one_answer(settings, people, monkeypatch):
    monkeypatch.setattr(
        kept_pages, "version_of", lambda *_: kept_pages.Version("d", (1, 1), (1, 1))
    )
    pages, built, start = KeptPages(), [], threading.Barrier(5)

    def build():
        built.append(1)
        return "page", 1

    def ask():
        start.wait()
        pages.get("today", None, people[0], settings, build)

    threads = [threading.Thread(target=ask) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert built == [1]


def test_the_website_shows_a_change_at_once(browser):
    hr = browser("Meera Nair")
    hr.app.state.kept_pages = KeptPages()
    before = hr.data("/hr/today")["needs"], hr.data("/hr/overview")
    assert (hr.data("/hr/today")["needs"], hr.data("/hr/overview")) == before
    joiner = hr.data("/hr/joiners?search=Priya")[0]
    path = f"/hr/joiners/{joiner['assignment_id']}/remove"
    assert hr.change(path, {"reason": "Did not join"}).status_code == 200
    assert hr.data("/hr/overview")["active_joiners"] == before[1]["active_joiners"] - 1
    assert hr.data("/hr/joiners?search=Priya") == []


def test_a_second_look_writes_nothing_and_loads_everyone_together(browser, session):
    hr, seen = browser("Meera Nair"), []

    def note(_connection, _cursor, statement, *_):
        seen.append(statement)

    event.listen(get_engine(), "before_cursor_execute", note)
    try:
        hr.data("/hr/today")  # The first look also writes what is new.
        first = len(seen)
        # The database may now return the steps in another order, which is not a change.
        tasks = session.scalars(select(TaskInstance.id).order_by(TaskInstance.id.desc())).all()
        for task_id in tasks:
            session.execute(
                update(TaskInstance)
                .where(TaskInstance.id == task_id)
                .values(rework_count=TaskInstance.rework_count)
            )
        session.commit()
        seen.clear()
        hr.data("/hr/today")
    finally:
        event.remove(get_engine(), "before_cursor_execute", note)
    assert [s for s in seen if s.startswith(("INSERT", "UPDATE"))] == []
    assert first < 60 and len(seen) < 30
