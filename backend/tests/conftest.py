from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.database import get_engine
from app.core.settings import Settings, get_settings
from app.models import OnboardingAssignment, TaskInstance, User
from app.seed import seed


@pytest.fixture(scope="session")
def settings() -> Settings:
    settings = get_settings()
    if settings.app_env != "test":
        pytest.exit("Set APP_ENV=test and point DATABASE_URL at a test database.", returncode=2)
    return settings


@pytest.fixture(scope="session")
def engine(settings: Settings) -> Engine:
    command.upgrade(Config(Path(__file__).parents[1] / "alembic.ini"), "head")
    return get_engine()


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
