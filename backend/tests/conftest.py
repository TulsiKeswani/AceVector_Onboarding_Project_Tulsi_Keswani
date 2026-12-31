import os
import secrets
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx
import pytest
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from app.core.settings import ENV_FILE

# Uses TEST_DATABASE_URL from .env unless the test settings are already in place, as in CI.
_saved = dotenv_values(ENV_FILE)
_test_url = _saved.get("TEST_DATABASE_URL")
if "DATABASE_URL" not in os.environ and _test_url:
    if _test_url == _saved.get("DATABASE_URL"):
        pytest.exit("TEST_DATABASE_URL must not be your real database.", returncode=2)
    os.environ.update(APP_ENV="test", DATABASE_URL=_test_url)
# Tests never call a real AI, email or storage service.
os.environ.update(GROQ_API_KEY="", GEMINI_API_KEY="", BREVO_API_KEY="", STORAGE_SECRET_KEY="")
os.environ["DOCUMENT_KEY"] = ""
os.environ.setdefault("JWT_SECRET", secrets.token_hex(32))
os.environ.setdefault("DEMO_PASSWORD", secrets.token_urlsafe(16))
os.environ["CORS_ORIGINS"] = "http://localhost:5173"

from app.ai import client as ai_client
from app.api.assistant import get_providers
from app.api.deps import SESSION_COOKIE, get_session
from app.core.access import Actor
from app.core.database import get_engine
from app.core.security import create_token
from app.core.settings import Settings, get_settings
from app.main import create_app
from app.models import OnboardingAssignment, RateLimit, TaskInstance, User
from app.seed import seed


@pytest.fixture(scope="session")
def settings() -> Settings:
    settings = get_settings()
    if settings.app_env != "test":
        pytest.exit("Set TEST_DATABASE_URL in .env to a separate, empty database.", returncode=2)
    return settings


@pytest.fixture(scope="session")
def engine(settings: Settings) -> Engine:
    command.upgrade(Config(Path(__file__).parents[1] / "alembic.ini"), "head")
    engine = get_engine()
    with engine.begin() as connection:
        connection.execute(delete(RateLimit))
    return engine


@pytest.fixture(scope="session")
def seeded_connection(engine: Engine, settings: Settings):
    """Seed once inside a transaction that is never committed."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(connection, join_transaction_mode="create_savepoint") as session:
            seed(session, settings)
            session.commit()
        yield connection
        transaction.rollback()


@pytest.fixture
def session(seeded_connection) -> Iterator[Session]:
    """Each test gets the seeded data and undoes its own changes."""
    savepoint = seeded_connection.begin_nested()
    with Session(seeded_connection, join_transaction_mode="create_savepoint") as session:
        yield session
    savepoint.rollback()


@pytest.fixture
def actor(session: Session) -> Callable[[str], Actor]:
    def find(name: str) -> Actor:
        return Actor.from_user(session.scalars(select(User).where(User.full_name == name)).one())

    return find


@pytest.fixture
def assignment(session: Session) -> Callable[[str], OnboardingAssignment]:
    def find(name: str) -> OnboardingAssignment:
        query = select(OnboardingAssignment).join(OnboardingAssignment.employee)
        return session.scalars(query.where(User.full_name == name)).one()

    return find


@pytest.fixture
def task(assignment) -> Callable[[str, str], TaskInstance]:
    def find(name: str, key: str) -> TaskInstance:
        return next(t for t in assignment(name).tasks if t.definition.key == key)

    return find


class Browser(TestClient):
    """A signed-in person using the API from the website."""

    def send_change(self, method: str, path: str, body=None, key: str | None = None):
        headers = {"Idempotency-Key": key or secrets.token_hex(16)}
        return self.request(method, f"/api{path}", json=body, headers=headers)

    def change(self, path: str, body=None, key: str | None = None):
        return self.send_change("POST", path, body, key)

    def data(self, path: str):
        response = self.get(f"/api{path}")
        assert response.status_code == 200, response.text
        return response.json()["data"]


@pytest.fixture
def browser(session: Session, settings: Settings) -> Callable[[str | None], Browser]:
    app = create_app()

    def override() -> Iterator[Session]:
        """Like the real one: anything the request did not commit is undone."""
        session.commit()
        with Session(
            session.connection(),
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,  # The same as session_factory().
        ) as fresh:
            yield fresh
        session.expire_all()

    app.dependency_overrides[get_session] = override

    def sign_in(name: str | None = None) -> Browser:
        browser = Browser(app, raise_server_exceptions=False)
        if name is not None:
            user = session.scalars(select(User).where(User.full_name == name)).one()
            browser.cookies.set(SESSION_COOKIE, create_token(user.id, settings), path="/api")
        return browser

    return sign_in


@pytest.fixture
def ai(browser, settings, monkeypatch, engine):
    """Replaces the AI services. Each handler gets the request and returns a response."""
    with engine.begin() as connection:  # Tests share one person, but not their hourly limit.
        connection.execute(delete(RateLimit))
    monkeypatch.setattr(ai_client, "RETRY_DELAY_SECONDS", 0)
    sent: list[httpx.Request] = []

    def connect(name: str, handler: Callable[[httpx.Request], httpx.Response] | None):
        def record(request: httpx.Request) -> httpx.Response:
            sent.append(request)
            return handler(request)

        person = browser(name)
        keys = {
            "groq_api_key": "groq-test",
            "groq_model": "groq-model",
            "groq_base_url": "https://groq.example.com",
            "gemini_api_key": "gemini-test",
            "gemini_model": "gemini-model",
            "gemini_base_url": "https://gemini.example.com",
        }
        if handler is None:
            keys = dict.fromkeys(keys, "")
        config = type(settings)(**(settings.model_dump() | keys))
        http = httpx.Client(transport=httpx.MockTransport(record))
        person.app.dependency_overrides[get_providers] = lambda: ai_client.configured_providers(
            config, http
        )
        return person, sent

    return connect
