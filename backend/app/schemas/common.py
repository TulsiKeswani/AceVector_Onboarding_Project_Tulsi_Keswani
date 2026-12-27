import uuid
from collections.abc import Sequence
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.core.middleware import request_id_var

# "company" is the same for everyone and is added to the plan once.
GivenBy = Literal["company", "manager", "hr"]


class RequestModel(BaseModel):
    """Base for request bodies: unknown fields are rejected."""

    model_config = ConfigDict(extra="forbid")


ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]

Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$"
    ),
]


class Pagination(BaseModel):
    limit: int
    offset: int
    total: int


def page[T](items: Sequence[T], limit: int, offset: int) -> tuple[list[T], Pagination]:
    """One page of a list that is already in memory."""
    return list(items[offset : offset + limit]), Pagination(
        limit=limit, offset=offset, total=len(items)
    )


class Meta(BaseModel):
    request_id: str
    pagination: Pagination | None = None


class Envelope[T](BaseModel):
    data: T
    meta: Meta


def ok[T](data: T, pagination: Pagination | None = None) -> Envelope[T]:
    return Envelope(data=data, meta=Meta(request_id=request_id_var.get(), pagination=pagination))


class Saved(BaseModel):
    """Result of any change. Screens reload what they show."""

    id: uuid.UUID
    status: str
