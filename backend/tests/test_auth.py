import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from sqlalchemy import select

from app.api.deps import SESSION_COOKIE
from app.core.errors import RateLimitedError
from app.core.rate_limit import check_rate
from app.core.security import create_token
from app.models import User


def _login(client, email, password, **headers):
    body = {"email": email, "password": password}
    return client.post("/api/auth/login", json=body, headers=headers)


def test_sign_in_and_out(browser, settings):
    client = browser()
    password = settings.demo_password.get_secret_value()
    response = _login(client, " Aarav.Mehta@example.com ", password)
    assert response.status_code == 200
    assert response.json()["data"]["has_onboarding"] is True
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert "password" not in response.text
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_unknown_email_and_wrong_password_look_the_same(browser):
    client = browser()
    wrong = _login(client, "aarav.mehta@example.com", "nope")
    unknown = _login(client, "nobody@example.com", "nope")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"] == unknown.json()["error"]


def test_person_without_a_password_cannot_sign_in(browser, session, settings):
    user = session.scalars(select(User).where(User.full_name == "Tara Bose")).one()
    user.password_hash = None
    password = settings.demo_password.get_secret_value()
    assert _login(browser(), user.email, password).status_code == 401


def test_repeated_sign_in_attempts_are_limited(browser):
    client, email = browser(), f"{secrets.token_hex(4)}@example.com"
    codes = [_login(client, email, "nope").status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]
    assert "Retry-After" in _login(client, email, "nope").headers


def test_rate_limit_window_restarts(engine):
    subject = secrets.token_hex(8)
    check_rate("test", subject, 1, timedelta(hours=1))
    with pytest.raises(RateLimitedError):
        check_rate("test", subject, 1, timedelta(hours=1))
    check_rate("test", subject, 1, timedelta(0))


def test_forged_expired_and_deactivated_sessions_are_refused(browser, session, settings):
    user = session.scalars(select(User).where(User.full_name == "Aarav Mehta")).one()
    expired = settings.model_copy(update={"session_hours": -1})
    forged = jwt.encode({"sub": str(user.id), "exp": 9999999999}, "x" * 32, "HS256")
    unsigned = jwt.encode({"sub": str(user.id), "exp": 9999999999}, None, "none")
    for token in (
        forged,
        unsigned,
        create_token(user.id, expired),
        create_token(uuid.uuid4(), settings),
        "junk",
    ):
        client = browser()
        client.cookies.set(SESSION_COOKIE, token, path="/api")
        assert client.get("/api/auth/me").status_code == 401

    client = browser("Aarav Mehta")
    assert client.get("/api/auth/me").status_code == 200
    user.is_active = False
    assert client.get("/api/auth/me").status_code == 401


def test_signing_out_also_stops_a_copy_of_the_cookie(browser):
    client, other = browser("Aarav Mehta"), browser("Aarav Mehta")
    token = client.cookies.get(SESSION_COOKIE)
    assert client.post("/api/auth/logout").status_code == 204

    thief = browser()
    thief.cookies.set(SESSION_COOKIE, token, path="/api")
    assert thief.get("/api/auth/me").status_code == 401
    assert thief.post("/api/auth/logout").status_code == 204  # Safe to repeat.
    # The same person on another device stays signed in.
    assert other.get("/api/auth/me").status_code == 200


def test_a_new_password_ends_earlier_sign_ins(browser, session):
    client = browser("Aarav Mehta")
    user = session.scalars(select(User).where(User.full_name == "Aarav Mehta")).one()
    user.password_set_at = datetime.now(UTC) + timedelta(seconds=2)
    assert client.get("/api/auth/me").status_code == 401


def test_made_up_addresses_do_not_get_around_the_limit(browser, monkeypatch):
    monkeypatch.setattr("app.api.auth.PER_SERVICE", 3)
    real = f"198.51.100.{secrets.token_hex(4)}"
    client = browser()

    def attempt() -> int:
        made_up = {"X-Forwarded-For": f"{secrets.token_hex(4)}, {real}"}
        return _login(client, f"{secrets.token_hex(4)}@example.com", "nope", **made_up).status_code

    assert [attempt() for _ in range(4)] == [401] * 3 + [429]


def test_other_websites_cannot_send_changes(browser, settings):
    password = settings.demo_password.get_secret_value()
    email = "priya.nair@example.com"
    client = browser()
    assert _login(client, email, password, Origin="https://evil.example").status_code == 403
    assert _login(client, email, password, Origin="http://localhost:5173").status_code == 200


def test_errors_and_headers_are_consistent(browser):
    client = browser()
    response = client.post("/api/auth/login", json={"email": "secret-value", "password": "x"})
    body = response.json()
    assert response.status_code == 422
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["request_id"] == response.headers["X-Request-ID"]
    assert "secret-value" not in response.text
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert client.get("/api/missing").json()["error"]["code"] == "HTTP_ERROR"
    assert _login(client, "a@b.c", "x" * 70_000).status_code == 413
    assert client.get("/api/health").json() == {"status": "ok"}
