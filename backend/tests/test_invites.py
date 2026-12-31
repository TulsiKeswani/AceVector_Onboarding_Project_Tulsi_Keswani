"""Welcome emails: what they hold, what happens when they fail, and who may cause one."""

import json
import uuid

import httpx
import pytest
from sqlalchemy import select

from app.api.hr import _count_email, get_mailer
from app.core.access import Actor
from app.core.settings import Settings
from app.email import client as email_client
from app.email.client import Email, EmailResult, Mailer
from app.models import AuditLog, User
from app.models.enums import UserRole

SITE = "https://onboarding.example.com"
SETUP = {
    "brevo_api_key": "brevo-test",
    "brevo_base_url": "https://mail.example.com/v3",
    "email_from": "people@example.com",
    "email_from_name": "People Team",
    "website_url": SITE,
}


@pytest.fixture
def mail(browser, settings, monkeypatch):
    """HR with a pretend email service. Returns HR and every request the service got."""
    monkeypatch.setattr(email_client, "RETRY_DELAY_SECONDS", 0)
    monkeypatch.setattr("app.api.hr.check_rate", lambda *_: None)

    def connect(handler=lambda _: httpx.Response(201), **changes):
        sent: list[httpx.Request] = []

        def record(request):
            sent.append(request)
            return handler(request)

        config = type(settings)(**(settings.model_dump() | SETUP | changes))
        hr = browser("Meera Nair")
        http = httpx.Client(transport=httpx.MockTransport(record))
        hr.app.dependency_overrides[get_mailer] = lambda: Mailer(http, config)
        from app.core.settings import get_settings

        hr.app.dependency_overrides[get_settings] = lambda: config
        return hr, sent

    return connect


def _body(hr, settings, **changes):
    options = hr.data("/hr/options")
    pick = lambda key, name: next(o["id"] for o in options[key] if o["name"] == name)  # noqa: E731
    return {
        "full_name": "Devika <b>Shah</b>",
        "email": "devika.shah@example.com",
        "department_id": pick("departments", "Product"),
        "template_key": "product_associate",
        "manager_id": pick("managers", "Tara Bose"),
        "buddy_id": pick("buddies", "Arjun Das"),
        "phone": "+91 98765 43210",
        "joining_date": settings.today().isoformat(),
    } | changes


def _detail(hr, joiner_id):
    return hr.data(f"/hr/joiners/{joiner_id}")


def _add(hr, settings, key=None, **changes):
    response = hr.change("/hr/joiners", _body(hr, settings, **changes), key=key)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_adding_a_joiner_emails_a_working_private_link(mail, browser, settings, session):
    hr, sent = mail()
    saved = _add(hr, settings)
    assert saved["status"] == "invite_sent"
    detail = _detail(hr, saved["id"])
    assert (detail["invite_status"], detail["phone"]) == ("sent", "+91 98765 43210")
    assert detail["buddy_name"] == "Arjun Das"
    assert "CANDIDATE_INVITE_SENT" in {h["action"] for h in detail["history"]}

    assert len(sent) == 1
    assert sent[0].headers["api-key"] == "brevo-test"
    email = json.loads(sent[0].content)
    assert email["to"][0]["email"] == "devika.shah@example.com"
    assert email["subject"] == "Welcome to AceVector — Your Onboarding Portal Access"
    for part in ("Product Associate", "Tara Bose", "Arjun Das", SITE):
        assert part in email["htmlContent"] and part in email["textContent"]
    assert "<b>Shah" not in email["htmlContent"]  # Typed text cannot add HTML.

    token = email["textContent"].split(f"{SITE}/welcome#")[1].split()[0]
    user = session.scalars(select(User).where(User.email == "devika.shah@example.com")).one()
    assert token not in (user.invite_hash or "")
    assert token not in json.dumps(detail) + json.dumps(saved)
    logs = session.scalars(select(AuditLog)).all()
    assert not any(x in str([(e.before, e.after) for e in logs]) for x in (token, "98765"))
    accepted = browser().post(
        "/api/auth/accept-invite", json={"token": token, "password": "a-long-new-password"}
    )
    assert accepted.status_code == 200
    assert _detail(hr, saved["id"])["invite_status"] == "activated"
    # The open sample account cannot send a link that replaces someone's password.
    assert hr.post(f"/api/hr/joiners/{saved['id']}/invite-email").status_code == 403


def _raise(error):
    def handler(request):
        raise error("no answer", request=request)

    return handler


@pytest.mark.parametrize(
    ("handler", "result", "calls"),
    [
        (_raise(httpx.ReadTimeout), "timed_out", 1),  # It may have gone out, so no second try.
        (_raise(httpx.ConnectError), "unavailable", 2),
        (lambda _: httpx.Response(429), "busy", 1),
        (lambda _: httpx.Response(503), "unavailable", 2),
        (lambda _: httpx.Response(401), "refused", 1),
    ],
)
def test_a_failed_email_never_loses_the_joiner(mail, settings, session, handler, result, calls):
    hr, sent = mail(handler)
    saved = _add(hr, settings)
    assert saved["status"] == "invite_failed"
    assert len(sent) == calls
    detail = _detail(hr, saved["id"])
    assert (detail["invite_status"], len(detail["tasks"])) == ("failed", 22)
    log = session.scalars(select(AuditLog).where(AuditLog.action == "CANDIDATE_INVITE_FAILED"))
    assert log.one().after == {"result": result}


def test_sending_again_replaces_the_link(mail, browser, settings):
    answers = [httpx.Response(429), httpx.Response(201), httpx.Response(201)]
    hr, sent = mail(lambda _: answers.pop(0))
    saved = _add(hr, settings)
    path = f"/api/hr/joiners/{saved['id']}/invite-email"
    assert [hr.post(path).json()["data"]["status"] for _ in range(2)] == ["sent", "sent"]
    first, _, last = (
        json.loads(r.content)["textContent"].split("/welcome#")[1].split()[0] for r in sent
    )
    accept = "/api/auth/accept-invite"
    password = "a-long-new-password"
    old = browser().post(accept, json={"token": first, "password": password})
    assert old.status_code == 422
    new = browser().post(accept, json={"token": last, "password": password})
    assert new.status_code == 200


def test_a_repeated_request_sends_one_email(mail, settings):
    hr, sent = mail()
    first = _add(hr, settings, key="add-devika-1")
    assert _add(hr, settings, key="add-devika-1") == first
    assert len(sent) == 1


def test_hr_can_choose_not_to_send(mail, settings):
    hr, sent = mail()
    saved = _add(hr, settings, send_invite=False)
    assert (saved["status"], sent) == ("added", [])
    assert _detail(hr, saved["id"])["invite_status"] == "not_sent"


def test_without_a_key_the_joiner_is_added_and_hr_is_told(mail, settings):
    hr, sent = mail(**dict.fromkeys(SETUP, ""))
    saved = _add(hr, settings)
    assert (saved["status"], sent) == ("invite_failed", [])
    reply = hr.post(f"/api/hr/joiners/{saved['id']}/invite-email").json()["data"]
    assert "not set up" in reply["message"]


def test_visitors_of_the_public_demo_cannot_email_strangers(mail, settings):
    hr, sent = mail(demo_sign_in=True, email_allowed_recipients="me@example.org, @team.example")
    assert _add(hr, settings)["status"] == "invite_failed"
    assert sent == []
    for address in ("ME@example.org", "anyone@team.example"):
        assert _add(hr, settings, email=address)["status"] == "invite_sent"
    # Looks similar, but it is another domain.
    assert _add(hr, settings, email="x@evil-team.example")["status"] == "invite_failed"
    assert len(sent) == 2


def test_hr_with_a_password_can_email_anyone_while_the_sample_cannot(
    mail, browser, settings, session
):
    _, sent = mail(demo_sign_in=True, email_allowed_recipients="me@example.org")
    visitor, hr = browser(), browser()
    assert visitor.post("/api/auth/sample", json={"key": "hr"}).status_code == 200
    person = session.scalars(select(User).where(User.full_name == "Meera Nair")).one()
    login = {"email": person.email, "password": settings.demo_password.get_secret_value()}
    assert hr.post("/api/auth/login", json=login).status_code == 200

    saved = _add(visitor, settings)
    assert (saved["status"], sent) == ("invite_failed", [])
    path = f"/api/hr/joiners/{saved['id']}/invite-email"
    assert "sample account" in visitor.post(path).json()["data"]["message"]
    # The same person, joiner and address. Only the way they signed in differs.
    assert hr.post(path).json()["data"]["status"] == "sent"
    assert _add(hr, settings, email="someone@example.net")["status"] == "invite_sent"
    assert len(sent) == 2


def test_visitors_cannot_use_up_the_emails_of_hr_with_a_password(monkeypatch):
    counted = []
    monkeypatch.setattr("app.api.hr.check_rate", lambda kind, *_: counted.append(kind))
    person = uuid.uuid4()
    for with_password in (False, True):
        _count_email(Actor(person, UserRole.HR, with_password), uuid.uuid4())
    assert counted[1] != counted[3]


def test_emails_are_limited(browser, settings, session):
    hr = browser("Meera Nair")
    joiner = _add(hr, settings, send_invite=False)["id"]
    codes = [hr.post(f"/api/hr/joiners/{joiner}/invite-email").status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]


def test_buddy_and_phone_are_checked(mail, settings):
    hr, _ = mail()
    people = {j["full_name"]: j for j in hr.data("/hr/joiners")}
    detail = _detail(hr, people["Sneha Iyer"]["assignment_id"])
    for bad in (
        {"buddy_id": detail["manager_id"]},
        {"buddy_id": "00000000-0000-0000-0000-000000000000"},
        {"phone": "call me"},
        {"phone": "1"},
    ):
        assert hr.change("/hr/joiners", _body(hr, settings, **bad)).status_code == 422, bad


@pytest.mark.parametrize("missing", ["brevo_base_url", "email_from", "email_from_name"])
def test_a_key_needs_its_other_settings(missing):
    base = {"jwt_secret": "x" * 32, "database_url": "postgresql://app:pw@db.example.com/x"}
    with pytest.raises(ValueError, match=missing.upper()):
        Settings(_env_file=None, **(base | SETUP | {missing: ""}))
    with pytest.raises(ValueError, match="WEBSITE_URL must use https"):
        Settings(_env_file=None, **(base | SETUP | {"website_url": "http://site.example.com"}))


def test_a_mailer_without_a_key_sends_nothing(settings):
    http = httpx.Client(transport=httpx.MockTransport(lambda _: pytest.fail("sent")))
    email = Email("a@example.com", "A", "Hi", "<p>Hi</p>", "Hi")
    assert Mailer(http, settings).send(email, with_password=True) == EmailResult.NOT_SET_UP
