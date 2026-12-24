import pytest
from pydantic import ValidationError

from app.core.settings import Settings

BASE = {"jwt_secret": "x" * 32, "database_url": "postgresql://app:pw@db.example.com/onboarding"}


def _load(**changes) -> Settings:
    return Settings(_env_file=None, **(BASE | changes))


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+psycopg"])
def test_cloud_database_address_works_as_copied(scheme):
    rest = "app:p%40ss@db.example.com/onboarding?sslmode=require&channel_binding=require"
    settings = _load(database_url=f"{scheme}://{rest}")
    assert settings.database_url == f"postgresql+psycopg://{rest}"


@pytest.mark.parametrize("address", ["", "mysql://db/x", "db.example.com/onboarding"])
def test_other_database_addresses_are_refused(address):
    with pytest.raises(ValidationError, match="DATABASE_URL must start with"):
        _load(database_url=address)


@pytest.mark.parametrize("name", ["groq", "gemini"])
def test_an_ai_key_needs_its_model_and_address(name):
    key = {f"{name}_api_key": "key"}
    with pytest.raises(ValidationError, match=f"{name.upper()}_MODEL"):
        _load(**key)
    with pytest.raises(ValidationError, match=f"{name.upper()}_BASE_URL"):
        _load(**key, **{f"{name}_model": "some-model"})
    assert _load().groq_api_key is None
