import uuid

from pydantic import BaseModel, Field

from app.models.enums import UserRole
from app.schemas.common import Email, RequestModel


class LoginIn(RequestModel):
    email: Email
    password: str = Field(min_length=1, max_length=128)


class AcceptInviteIn(RequestModel):
    token: str = Field(min_length=20, max_length=128)
    password: str = Field(min_length=12, max_length=128)


class SampleIn(RequestModel):
    key: str = Field(min_length=1, max_length=32)


class SampleOut(BaseModel):
    """A sample account anyone may look around with."""

    key: str
    title: str
    about: str
    full_name: str


class MeOut(BaseModel):
    id: uuid.UUID
    full_name: str
    role: UserRole
    designation: str
    has_onboarding: bool
    is_buddy: bool
    # Whether HR may use the walkthrough controls on this server.
    demo_controls: bool
    # A shared account that anyone can open, so nothing private belongs in it.
    is_sample: bool
