"""Reads a list of candidates from an Excel or CSV file. The file is never stored or logged."""

import csv
import io
import re
import unicodedata
import zipfile
from collections.abc import Iterable, Iterator
from datetime import date, datetime

from openpyxl import load_workbook  # type: ignore[import-untyped]

from app.core.errors import InvalidRequestError, TooLargeError
from app.schemas.sheets import SheetColumnOut, SheetOut, SheetRowOut

MAX_SHEET_BYTES = 2 * 1024 * 1024
MAX_ROWS, MAX_COLUMNS, MAX_CELL = 2000, 50, 300
# A small file can unpack into a huge one, so its real size is checked first.
MAX_UNPACKED_BYTES = 30 * 1024 * 1024
# Rows looked at, counting empty ones.
MAX_LINES = 20_000
# Titles and notes may stand above the row with the column names.
HEADER_WITHIN = 20

_UNREADABLE = "We could not read this file. Save it again as .xlsx or .csv and try once more."
_ERRORS = {"#N/A", "#REF!", "#VALUE!", "#NAME?", "#DIV/0!", "#NULL!", "#NUM!"}

Line = tuple[int, list[str]]


def read_sheet(name: str, content: bytes, sheet: str | None = None) -> SheetOut:
    if len(content) > MAX_SHEET_BYTES:
        raise TooLargeError("Sheets can be up to 2 MB. Keep only the candidate list and try again.")
    if content.startswith(b"PK\x03\x04"):
        names, current, lines = _excel(content, sheet)
    elif content.startswith(b"\xd0\xcf\x11\xe0"):
        # Old Excel files and Excel files with a password start the same way.
        raise InvalidRequestError(
            "This is an old Excel file or it has a password. "
            "Save a copy as .xlsx without a password and try again."
        )
    elif name.lower().endswith((".csv", ".tsv", ".txt")):
        names, current, lines = [], "", list(_filled(_csv(content)))
    else:
        raise InvalidRequestError("Choose an Excel (.xlsx) or CSV file.")
    return _table(names, current, lines)


def clean(value: object) -> str:
    """What a person sees in the cell, without hidden characters or extra spaces."""
    if value is None or isinstance(value, bool):
        return "" if value is None else str(value)
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    plain = unicodedata.normalize("NFKC", str(value))
    seen = "".join(c if c.isspace() or unicodedata.category(c)[0] != "C" else "" for c in plain)
    text = " ".join(seen.split())
    return "" if text in _ERRORS else text[:MAX_CELL]


def _filled(rows: Iterable[Iterable[object]]) -> Iterator[Line]:
    """Rows with something in them, with the row number the person sees in their sheet."""
    found = 0
    for number, row in enumerate(rows, start=1):
        if number > MAX_LINES:
            raise TooLargeError("This sheet is too long. Copy the list into a new sheet.")
        cells = [clean(cell) for cell in row]
        while cells and not cells[-1]:
            cells.pop()
        if not cells:
            continue
        if len(cells) > MAX_COLUMNS:
            raise TooLargeError(f"This sheet has more than {MAX_COLUMNS} columns.")
        found += 1
        if found > MAX_ROWS + HEADER_WITHIN:
            raise TooLargeError(f"Sheets can have up to {MAX_ROWS:,} rows. Split it and try again.")
        yield number, cells


def _excel(content: bytes, wanted: str | None) -> tuple[list[str], str, list[Line]]:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as packed:
            if sum(part.file_size for part in packed.infolist()) > MAX_UNPACKED_BYTES:
                raise TooLargeError("This sheet is too big. Copy the list into a new sheet.")
        # Reads saved results only: formulas, macros and links in the file never run.
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=True, keep_links=False)
        try:
            sheets = [s for s in book.worksheets if s.sheet_state == "visible"]
            names = [s.title for s in sheets]
            if wanted is not None and wanted not in names:
                raise InvalidRequestError("This sheet is not in the file any more.")
            for sheet in sheets:
                if wanted is not None and sheet.title != wanted:
                    continue
                sheet.reset_dimensions()  # Some programs save a wrong size.
                lines = list(_filled(sheet.iter_rows(values_only=True)))
                # Starts with the first sheet that has a list.
                if lines or wanted is not None:
                    return names, sheet.title, lines
            return names, "", []
        finally:
            book.close()
    except (InvalidRequestError, TooLargeError):
        raise
    except Exception as error:  # Broken files fail in many different ways.
        raise InvalidRequestError(_UNREADABLE) from error


def _csv(content: bytes) -> Iterator[list[str]]:
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings = ["utf-16"]
    else:
        encodings = ["utf-8-sig", "cp1252"]
    text = None
    for encoding in encodings:
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None or "\0" in text:
        raise InvalidRequestError(_UNREADABLE)
    start = "\n".join(text.splitlines()[:HEADER_WITHIN])
    # Excel saves CSV files with ";" in some countries.
    divider = max(",;\t|", key=start.count)
    try:
        yield from csv.reader(io.StringIO(text, newline=""), delimiter=divider)
    except csv.Error as error:
        raise InvalidRequestError(_UNREADABLE) from error


def _letter(index: int) -> str:
    text, index = "", index + 1
    while index:
        index, rest = divmod(index - 1, 26)
        text = chr(65 + rest) + text
    return text


def _table(names: list[str], current: str, lines: list[Line]) -> SheetOut:
    if not lines:
        return SheetOut(sheets=names, sheet=current, columns=[], rows=[], suggested={})
    # The column names are the first row about as full as the fullest one near the top.
    filled = [sum(1 for cell in cells if cell) for _, cells in lines[:HEADER_WITHIN]]
    at = next(n for n, count in enumerate(filled) if count >= max(filled) * 0.6)
    header, body = lines[at][1], lines[at + 1 :]
    if len(body) > MAX_ROWS:
        raise TooLargeError(f"Sheets can have up to {MAX_ROWS:,} rows. Split it and try again.")
    width = max(len(cells) for cells in [header, *(cells for _, cells in body)])
    header = header + [""] * (width - len(header))
    columns = [
        SheetColumnOut(
            index=n,
            name=f"Column {_letter(n)}"
            if not title
            else f"{title} (column {_letter(n)})"
            if header.count(title) > 1
            else title,
        )
        for n, title in enumerate(header)
        # A column with no name and nothing in it is only empty space.
        if title or any(len(cells) > n and cells[n] for _, cells in body)
    ]
    return SheetOut(
        sheets=names,
        sheet=current,
        columns=columns,
        rows=[SheetRowOut(row=n, cells=c + [""] * (width - len(c))) for n, c in body],
        suggested=_suggest(header),
    )


# How people often name each column, best first. HR sees the choice and can change it.
_USUAL = {
    "name": ["fullname", "candidatename", "studentname", "employeename", "name", "firstname"],
    "last_name": ["lastname", "surname"],
    "email": ["workemail", "email", "emailid", "emailaddress", "candidateemail", "mail", "mailid"],
    "role": ["role", "jobrole", "designation", "jobtitle", "position", "roleappliedfor", "profile"],
    "department": ["department", "dept", "team", "departmentname"],
    "status": [
        "finalstatus",
        "selectionstatus",
        "status",
        "candidatestatus",
        "applicationstatus",
        "result",
        "decision",
        "outcome",
    ],
}


def _suggest(header: list[str]) -> dict[str, int]:
    names = [re.sub(r"[\W_]", "", title.casefold()) for title in header]
    found = {
        field: names.index(match)
        for field, usual in _USUAL.items()
        if (match := next((u for u in usual if u in names), None)) is not None
    }
    # A last name is only needed next to a first name.
    if "last_name" in found and names[found.get("name", found["last_name"])] != "firstname":
        del found["last_name"]
    return found
