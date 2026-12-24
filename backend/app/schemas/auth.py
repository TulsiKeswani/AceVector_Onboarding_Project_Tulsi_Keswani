import uuid
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.models.enums import UserRole
from app.schemas.common import RequestModel


class LoginIn(RequestModel):
    email: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$"
        ),
    ]
    password: str = Field(min_length=1, max_length=128)


class MeOut(BaseModel):
    id: uuid.UUID
    full_name: str
    role: UserRole
    designation: str
    has_onboarding: bool
    is_buddy: bool
