"""What is new for a joiner: it appears, is theirs alone, and goes once they have looked."""

import pytest

JOINER, OTHER = "Aarav Mehta", "Priya Nair"
MANAGER, BUDDY = "Vikram Singh", "Karan Joshi"


@pytest.fixture
def joiner(browser, assignment):
    """Starts with nothing new, whatever the sample data holds."""
    person = browser(JOINER)
    for section in ("manager", "buddy", "hr"):
        assert person.post(f"/api/me/seen/{section}").status_code == 204
    support = person.data("/me/support")
    for item in support["interventions"]:
        person.change(f"/me/interventions/{item['id']}/acknowledge")
    for note in support["hr_notes"]:
        if not note["confidential"]:
            person.change(f"/me/hr-notes/{note['id']}/acknowledge")
    for item in person.data("/me/shared"):
        person.post(f"/api/me/shared/{item['id']}/opened")
    assert person.data("/me/new") == []
    return person


def _found(person):
    return [(n["section"], n["title"]) for n in person.data("/me/new")]


def test_a_shared_link_is_new_until_the_joiner_opens_it(joiner, browser, assignment):
    manager = browser(assignment(JOINER).manager.full_name)
    path = f"/manager/joiners/{assignment(JOINER).id}/links"
    links = {"links": [{"title": "Team wiki", "url": "https://example.com/wiki"}]}
    assert manager.change(path, links).status_code == 200
    (item,) = joiner.data("/me/new")
    assert (item["section"], item["shared"]["url"]) == ("files", "https://example.com/wiki")
    # Someone else can neither see it nor mark it as opened.
    opened = f"/api/me/shared/{item['id']}/opened"
    assert item["id"] not in {n["id"] for n in browser(OTHER).data("/me/new")}
    assert browser(OTHER).post(opened).status_code == 404
    assert len(joiner.data("/me/new")) == 1
    assert joiner.post(opened).status_code == joiner.post(opened).status_code == 204
    assert joiner.data("/me/new") == []


def test_buddy_answers_and_calls_are_new_until_seen(joiner, browser, assignment):
    buddy = browser(assignment(JOINER).buddy.full_name)
    asked = joiner.change("/me/buddy/questions", {"question": "Where is lunch?"}).json()["data"]
    slot = joiner.data("/me/buddy")["open_slots"][0]["id"]
    call = joiner.change("/me/buddy/calls", {"slot_id": slot}).json()["data"]
    # What they did themselves is not news.
    assert joiner.data("/me/new") == []
    buddy.change(f"/mentoring/questions/{asked['id']}/answer", {"answer": "Second floor"})
    buddy.change(f"/mentoring/calls/{call['id']}/confirm")
    assert _found(joiner) == [
        ("buddy", "Your call is confirmed"),
        ("buddy", "Your buddy answered you"),
    ]
    joiner.post("/api/me/seen/hr")
    assert len(joiner.data("/me/new")) == 2
    joiner.post("/api/me/seen/buddy")
    assert joiner.data("/me/new") == []


def test_an_offer_of_help_stays_new_until_it_is_acknowledged(joiner, browser, assignment):
    manager = browser(assignment(JOINER).manager.full_name)
    body = {"type": "buddy_pairing", "message": "Sit with your buddy on Friday"}
    path = f"/manager/joiners/{assignment(JOINER).id}/support"
    assert manager.change(path, body).status_code == 200
    joiner.post("/api/me/seen/manager")
    (item,) = joiner.data("/me/new")
    assert (item["section"], item["detail"]) == ("manager", body["message"])
    joiner.change(f"/me/interventions/{item['id']}/acknowledge")
    assert joiner.data("/me/new") == []


def test_an_answer_from_hr_is_new_until_seen(joiner, browser):
    hr = browser("Meera Nair")
    joiner.change("/me/hr-messages", {"message": "I need advice"})
    item = next(
        e
        for e in hr.data("/hr/escalations?limit=50")
        if e["kind"] == "joiner_message" and e["joiner_name"] == JOINER
    )
    hr.post(f"/api/hr/escalations/{item['id']}/open")
    sent = hr.change(f"/hr/escalations/{item['id']}/approve", {"message": "Can we talk?"})
    assert sent.status_code == 200, sent.text
    assert _found(joiner) == [("hr", "HR answered you")]
    joiner.post("/api/me/seen/hr")
    assert joiner.data("/me/new") == []


def test_only_joiners_have_news(browser):
    for name in (MANAGER, "Meera Nair"):
        assert browser(name).get("/api/me/new").status_code in {403, 404}
        assert browser(name).post("/api/me/seen/hr").status_code in {403, 404}
    assert browser(JOINER).post("/api/me/seen/everything").status_code == 422
