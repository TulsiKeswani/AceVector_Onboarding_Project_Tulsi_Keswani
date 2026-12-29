"""Documents for every role: HR adds, replaces and removes them, and everyone can open them."""

import uuid
from typing import Annotated
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Header, Query, Request, Response

from app.api.deps import Change, CurrentActor, DbSession
from app.api.sharing import (
    DOWNLOADS_PER_HOUR,
    HOUR,
    UPLOADS_PER_HOUR,
    AppStorage,
    as_download,
    keep_file,
    read_body,
)
from app.core.access import Actor
from app.core.rate_limit import check_rate
from app.schemas.common import Envelope, Saved, ok
from app.schemas.hr import CompanyDocumentsOut, CompanyLinkIn, NewCompanyLinkIn
from app.schemas.joiner import CompanyDocumentOut
from app.schemas.manager import FileDetails
from app.services import company_documents as documents
from app.services import shared
from app.services.tasks import valid_link

router = APIRouter(tags=["company documents"])


def hr_actor(actor: CurrentActor) -> Actor:
    documents.hr_only(actor)
    return actor


Hr = Annotated[Actor, Depends(hr_actor)]


async def hr_file(request: Request, _: Hr) -> bytes:
    """Read only after the person is known."""
    return await read_body(request)


HrFile = Annotated[bytes, Depends(hr_file)]
FileName = Annotated[str, Header(min_length=1, max_length=1000)]


@router.get("/company-documents")
def for_joiner(session: DbSession, actor: CurrentActor) -> Envelope[list[CompanyDocumentOut]]:
    return ok(documents.for_joiner(session, actor))


@router.get("/company-documents/{document_id}/file")
def open_file(
    document_id: uuid.UUID, session: DbSession, actor: CurrentActor, storage: AppStorage
) -> Response:
    found = documents.open_file(session, document_id)
    key, name, kind = found.storage_key or "", found.file_name or "file", found.content_type
    check_rate("download", str(actor.id), DOWNLOADS_PER_HOUR, HOUR)
    session.rollback()
    return as_download(storage.read(key), name, kind)


@router.get("/hr/company-documents")
def for_hr(session: DbSession, actor: Hr) -> Envelope[CompanyDocumentsOut]:
    return ok(documents.for_hr(session, actor))


@router.post("/hr/company-documents/link")
def add_link(body: NewCompanyLinkIn, change: Change, actor: Hr) -> Envelope[Saved]:
    def apply() -> Saved:
        content = {"url": valid_link(body.url)}
        return documents.add(change.session, actor, body.title, body.step_key, content)

    return ok(change.run(body, apply))


def _file(name: str, content: bytes, key: str) -> dict[str, object]:
    return {
        "storage_key": key,
        "file_name": name,
        "content_type": shared.content_type_of(name, content),
        "size_bytes": len(content),
    }


@router.post("/hr/company-documents/file")
def add_file(
    change: Change,
    actor: Hr,
    content: HrFile,
    storage: AppStorage,
    x_file_name: FileName,
    x_document_name: Annotated[str, Header(min_length=1, max_length=1000)],
    step_key: Annotated[str | None, Query(max_length=64)] = None,
) -> Envelope[Saved]:
    """The body is the file itself."""
    check_rate("upload", str(actor.id), UPLOADS_PER_HOUR, HOUR)
    name, title = shared.clean_name(unquote(x_file_name)), unquote(x_document_name).strip()
    key = documents.file_key(actor, change.key, content)
    file = _file(name, content, key)
    details = FileDetails(task_id=None, name=name, title=f"{title}|{step_key or ''}", key=key)
    if not documents.is_kept(change.session, key):
        documents.check_new(change.session, actor, title, step_key)

    def apply() -> Saved:
        return documents.add(change.session, actor, title, step_key, file)

    return ok(keep_file(change, storage, key, content, details, apply, documents.is_kept))


@router.post("/hr/company-documents/{document_id}/link")
def replace_with_link(
    document_id: uuid.UUID, body: CompanyLinkIn, change: Change, actor: Hr, storage: AppStorage
) -> Envelope[Saved]:
    old: list[str] = []

    def apply() -> Saved:
        content = {"url": valid_link(body.url)}
        saved, key = documents.replace(change.session, actor, document_id, content)
        old.extend([key] if key else [])
        return saved

    saved = change.run(body, apply)
    for key in old:
        storage.delete(key)
    return ok(saved)


@router.post("/hr/company-documents/{document_id}/file")
def replace_with_file(
    document_id: uuid.UUID,
    change: Change,
    actor: Hr,
    content: HrFile,
    storage: AppStorage,
    x_file_name: FileName,
) -> Envelope[Saved]:
    """The body is the file itself."""
    check_rate("upload", str(actor.id), UPLOADS_PER_HOUR, HOUR)
    name = shared.clean_name(unquote(x_file_name))
    key = documents.file_key(actor, change.key, content)
    file = _file(name, content, key)
    details = FileDetails(task_id=None, name=name, title=str(document_id), key=key)
    documents.check_replace(change.session, actor, document_id)
    old: list[str] = []

    def apply() -> Saved:
        saved, before = documents.replace(change.session, actor, document_id, file)
        old.extend([before] if before else [])
        return saved

    saved = keep_file(change, storage, key, content, details, apply, documents.is_kept)
    for before in old:
        storage.delete(before)
    return ok(saved)


@router.delete("/hr/company-documents/{document_id}")
def remove(
    document_id: uuid.UUID, change: Change, actor: Hr, storage: AppStorage
) -> Envelope[Saved]:
    old: list[str] = []

    def apply() -> Saved:
        saved, key = documents.remove(change.session, actor, document_id)
        old.extend([key] if key else [])
        return saved

    saved = change.run(None, apply)
    for key in old:
        storage.delete(key)
    return ok(saved)
