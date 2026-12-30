"""Adding many candidates from HR's own sheet."""

import uuid
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.common import Email, RequestModel

# Looked at together. Fewer can be added at once, see MAX_ADDED.
MAX_CHECKED = 500
MAX_ADDED = 100


class SheetColumnOut(BaseModel):
    index: int
    name: str


class SheetRowOut(BaseModel):
    # The row number in the person's own sheet.
    row: int
    cells: list[str]


class SheetOut(BaseModel):
    # Empty for a CSV file.
    sheets: list[str]
    sheet: str
    columns: list[SheetColumnOut]
    rows: list[SheetRowOut]
    # Columns that look right, by what they hold.
    suggested: dict[str, int]


CellText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=620)]
RowNumber = Annotated[int, Field(ge=1, le=1_100_000)]


class SheetPersonIn(RequestModel):
    """As written in the sheet, so anything may be wrong or missing."""

    row: RowNumber
    full_name: CellText
    email: CellText
    role: CellText = ""
    department: CellText = ""


class CheckSheetIn(RequestModel):
    people: Annotated[list[SheetPersonIn], Field(min_length=1, max_length=MAX_CHECKED)]


Match = Literal["exact", "guess", "none"]


class CheckedPersonOut(BaseModel):
    row: int
    full_name: str
    email: str
    role: str
    department: str
    # Someone with this email is already in the system, so they are skipped.
    already_added: bool
    # What HR has to correct in the sheet.
    problem: str | None
    template_key: str | None
    template_match: Match
    department_id: uuid.UUID | None
    department_match: Match
    manager_id: uuid.UUID | None


class CheckedSheetOut(BaseModel):
    people: list[CheckedPersonOut]
    most_at_once: int


class AddPersonIn(RequestModel):
    full_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)
    ]
    email: Email
    template_key: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    manager_id: uuid.UUID
    joining_date: date


class AddPeopleIn(RequestModel):
    people: Annotated[list[AddPersonIn], Field(min_length=1, max_length=MAX_ADDED)]


class WaitingInviteOut(BaseModel):
    assignment_id: uuid.UUID
    full_name: str
    email: str
    failed: bool


class WaitingInvitesOut(BaseModel):
    people: list[WaitingInviteOut]
    emails_per_hour: int
