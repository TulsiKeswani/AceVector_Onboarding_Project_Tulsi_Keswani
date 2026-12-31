import re
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self
from zoneinfo import ZoneInfo

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# The region is part of the address, as in https://s3.us-west-004.backblazeb2.com
STORAGE_ADDRESS = re.compile(r"https://s3\.([a-z0-9-]+)\.[a-z0-9.-]+$")
ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Environment configuration. Missing or invalid values stop startup."""

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    database_url: str
    app_env: Literal["development", "test", "production"] = "development"
    app_timezone: str = "Asia/Kolkata"
    survey_min_cohort: int = Field(default=3, ge=3)
    jwt_secret: SecretStr = Field(min_length=32)
    session_hours: int = Field(default=8, ge=1, le=24)
    cors_origins: str = ""
    demo_password: SecretStr | None = None
    demo_controls: bool = False
    demo_sign_in: bool = False
    groq_api_key: SecretStr | None = None
    groq_model: str = ""
    groq_base_url: str = ""
    gemini_api_key: SecretStr | None = None
    gemini_model: str = ""
    gemini_base_url: str = ""
    ai_timeout_seconds: float = Field(default=8, gt=0, le=30)
    brevo_api_key: SecretStr | None = None
    brevo_base_url: str = ""
    email_from: str = ""
    email_from_name: str = ""
    email_timeout_seconds: float = Field(default=8, gt=0, le=30)
    email_allowed_recipients: str = ""
    website_url: str = ""
    storage_endpoint: str = ""
    storage_bucket: str = ""
    storage_key_id: str = ""
    storage_secret_key: SecretStr | None = None
    # Locks files before they are stored. Without the same key they can never be opened again.
    document_key: SecretStr | None = Field(default=None, min_length=32)
    storage_timeout_seconds: float = Field(default=20, gt=0, le=60)

    @field_validator("database_url")
    @classmethod
    def _postgres_only(cls, value: str) -> str:
        scheme, separator, rest = value.strip().partition("://")
        if not separator or scheme not in {"postgres", "postgresql", "postgresql+psycopg"}:
            raise ValueError("DATABASE_URL must start with postgresql://")
        # Hosting services leave out the driver name that SQLAlchemy needs.
        return f"postgresql+psycopg://{rest}"

    @field_validator("groq_base_url", "gemini_base_url", "brevo_base_url", "storage_endpoint")
    @classmethod
    def _https_only(cls, value: str) -> str:
        if value and not value.startswith("https://"):
            raise ValueError("Service addresses must use https")
        return value.rstrip("/")

    @field_validator("app_timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (KeyError, ValueError) as exc:
            raise ValueError(f"Unknown time zone: {value}") from exc
        return value

    @field_validator(
        "demo_password",
        "groq_api_key",
        "gemini_api_key",
        "brevo_api_key",
        "storage_secret_key",
        "document_key",
        mode="before",
    )
    @classmethod
    def _blank_is_unset(cls, value: str | None) -> str | None:
        return value or None

    @model_validator(mode="after")
    def _ai_keys_need_a_model_and_address(self) -> Self:
        for name in ("groq", "gemini"):
            if getattr(self, f"{name}_api_key") is None:
                continue
            for part in ("model", "base_url"):
                if not getattr(self, f"{name}_{part}"):
                    variable = f"{name}_{part}".upper()
                    raise ValueError(f"Set {variable}, because {name.upper()}_API_KEY is set")
        return self

    @field_validator("website_url")
    @classmethod
    def _private_links_need_https(cls, value: str) -> str:
        local = value.startswith(("http://localhost", "http://127.0.0.1"))
        if value and not value.startswith("https://") and not local:
            raise ValueError("WEBSITE_URL must use https")
        return value.rstrip("/")

    @model_validator(mode="after")
    def _email_needs_a_sender_and_website(self) -> Self:
        if self.brevo_api_key is not None:
            for name in ("brevo_base_url", "email_from", "email_from_name", "website_url"):
                if not getattr(self, name):
                    raise ValueError(f"Set {name.upper()}, because BREVO_API_KEY is set")
        return self

    @model_validator(mode="after")
    def _storage_needs_an_address_and_key(self) -> Self:
        if self.storage_secret_key is not None:
            for name in ("storage_endpoint", "storage_bucket", "storage_key_id"):
                if not getattr(self, name):
                    raise ValueError(f"Set {name.upper()}, because STORAGE_SECRET_KEY is set")
            if not STORAGE_ADDRESS.match(self.storage_endpoint):
                raise ValueError("STORAGE_ENDPOINT must look like https://s3.<region>.<service>")
        return self

    @property
    def can_store_files(self) -> bool:
        return self.storage_secret_key is not None

    def may_email(self, address: str, *, with_password: bool) -> bool:
        """HR signed in with a password may email anyone. With DEMO_SIGN_IN on, anyone can open the
        sample HR account without one, and then only listed addresses get email.

        Otherwise a stranger could use this site to send email to other strangers.
        """
        if with_password or not self.demo_sign_in:
            return True
        allowed = {a.strip().lower() for a in self.email_allowed_recipients.split(",")} - {""}
        address = address.lower()
        return address in allowed or f"@{address.rpartition('@')[2]}" in allowed

    @property
    def allowed_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    def today(self) -> date:
        return datetime.now(ZoneInfo(self.app_timezone)).date()


@lru_cache
def get_settings() -> Settings:
    return Settings()
