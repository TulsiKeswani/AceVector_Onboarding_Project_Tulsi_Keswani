from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Environment configuration. Missing or invalid values stop startup."""

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    database_url: str
    app_env: Literal["development", "test", "production"] = "development"
    app_timezone: str = "Asia/Kolkata"
    survey_min_cohort: int = Field(default=3, ge=3)

    @field_validator("database_url")
    @classmethod
    def _postgres_only(cls, value: str) -> str:
        if not value.startswith("postgresql+psycopg://"):
            raise ValueError("DATABASE_URL must start with postgresql+psycopg://")
        return value

    @field_validator("app_timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (KeyError, ValueError) as exc:
            raise ValueError(f"Unknown time zone: {value}") from exc
        return value

    def today(self) -> date:
        return datetime.now(ZoneInfo(self.app_timezone)).date()


@lru_cache
def get_settings() -> Settings:
    return Settings()
