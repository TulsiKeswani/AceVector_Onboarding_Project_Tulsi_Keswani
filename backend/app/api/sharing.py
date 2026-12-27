"""Files and links from the manager to the joiner, and the joiner's own files for a step."""

import uuid
from collections.abc import Callable, Iterator
from datetime import timedelta
from typing import Annotated
from urllib.parse import quote, unquote

import httpx
from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import AppSettings, Change, CurrentActor, DbSession
from app.core.access import Actor
from app.core.errors import ForbiddenError, InvalidRequestError, TooLargeError
from app.core.middleware import MAX_UPLOAD_BYTES
from app.core.rate_limit import check_rate
from app.models.enums import UserRole
from app.schemas.common import Envelope, Saved, ok
from app.schemas.joiner import SharedItemOut
from app.schemas.manager import FileDetails, LinksIn, MaterialLinkIn
from app.services import documents, shared, template_files
from app.services.readiness import refresh_readiness
from app.services.tasks import name_for, valid_link
from app.services.team import managed_joiner
from app.storage.client import Storage

HOUR = timedelta(hours=1)
UPLOADS_PER_HOUR, DOWNLOADS_PER_HOUR = 60, 120

router = APIRouter(tags=["shared files and links"])


def get_storage(settings: AppSettings) -> Iterator[Storage]:
    with httpx.Client(timeout=settings.storage_timeout_seconds) as http:
        yield Storage(http, settings)


AppStorage = Annotated[Storage, Depends(get_storage)]


def manager_only(actor: CurrentActor) -> Actor:
    if actor.role != UserRole.MANAGER:
        raise ForbiddenError("Only the manager can share files and links.")
    return actor


Manager = Annotated[Actor, Depends(manager_only)]


async def read_body(request: Request) -> bytes:
    """Never more than the limit."""
    content = bytearray()
    async for part in request.stream():
        content += part
        if len(content) > MAX_UPLOAD_BYTES:
            raise TooLargeError("Files can be up to 10 MB. Share a link to a bigger one.")
    if not content:
        raise InvalidRequestError("This file is empty.")
    return bytes(content)


def keep_file(
    change: Change,
    storage: Storage,
    key: str,
    content: bytes,
    details: FileDetails,
    apply: Callable[[], Saved],
    is_kept: Callable[[Session, str], bool],
) -> Saved:
    """Stores the file, then saves who it belongs to. If that fails, the copy goes too."""
    # Frees the database connection while the file is on its way.
    change.session.rollback()
    storage.save(key, content)
    try:
        return change.run(details, apply)
    except Exception:
        # Not saved, so nobody could ever open the copy in storage.
        change.session.rollback()
        if not is_kept(change.session, key):
            storage.delete(key)
        raise


async def manager_file(request: Request, _: Manager) -> bytes:
    """Read only after the person is known."""
    return await read_body(request)


async def own_file(request: Request, _: CurrentActor) -> bytes:
    return await read_body(request)


@router.get("/me/shared")
def mine(session: DbSession, actor: CurrentActor) -> Envelope[list[SharedItemOut]]:
    return ok(shared.own_items(session, actor))


@router.post("/manager/joiners/{assignment_id}/links")
def add_links(
    assignment_id: uuid.UUID, body: LinksIn, change: Change, _: Manager, settings: AppSettings
) -> Envelope[Saved]:
    """Several at once: all are saved, or none."""

    def apply() -> Saved:
        session, actor = change.session, change.actor
        joiner = managed_joiner(session, actor, assignment_id, lock=True)
        task = shared.step_of(actor, joiner, body.task_id)
        for link in body.links:
            url = valid_link(link.url)
            shared.add_link(session, actor, joiner, task, link.title or name_for(url), url)
        refresh_readiness(session, joiner, settings)
        return Saved(id=assignment_id, status="shared")

    return ok(change.run(body, apply))


@router.post("/manager/joiners/{assignment_id}/files")
def add_file(
    assignment_id: uuid.UUID,
    change: Change,
    manager: Manager,
    content: Annotated[bytes, Depends(manager_file)],
    storage: AppStorage,
    settings: AppSettings,
    # In headers, not in the address, because addresses end up in logs.
    x_file_name: Annotated[str, Header(min_length=1, max_length=1000)],
    x_file_title: Annotated[str, Header(max_length=2000)] = "",
    task_id: uuid.UUID | None = None,
) -> Envelope[Saved]:
    """The body is the file itself."""
    session = change.session
    check_rate("upload", str(manager.id), UPLOADS_PER_HOUR, HOUR)
    name = shared.clean_name(unquote(x_file_name))
    content_type = shared.content_type_of(name, content)
    key = shared.file_key(assignment_id, manager, change.key, content)
    details = FileDetails(
        task_id=task_id,
        name=name,
        title=(unquote(x_file_title).strip() or name)[:200],
        key=key,
    )
    joiner = managed_joiner(session, manager, assignment_id)
    shared.step_of(manager, joiner, task_id)
    shared.check_room(session, assignment_id)

    def apply() -> Saved:
        joiner = managed_joiner(session, manager, assignment_id, lock=True)
        task = shared.step_of(manager, joiner, task_id)
        item = shared.add_file(
            session,
            manager,
            joiner,
            task,
            title=details.title,
            name=name,
            content_type=content_type,
            size=len(content),
            key=key,
        )
        refresh_readiness(session, joiner, settings)
        return Saved(id=item.id, status="shared")

    return ok(keep_file(change, storage, key, content, details, apply, shared.is_kept))


@router.delete("/manager/joiners/{assignment_id}/shared/{item_id}")
def remove(
    assignment_id: uuid.UUID,
    item_id: uuid.UUID,
    change: Change,
    manager: Manager,
    storage: AppStorage,
    settings: AppSettings,
) -> Envelope[Saved]:
    keys: list[str] = []

    def apply() -> Saved:
        joiner = managed_joiner(change.session, manager, assignment_id, lock=True)
        saved, key = shared.remove(change.session, manager, joiner, item_id)
        if key:
            keys.append(key)
        joiner = managed_joiner(change.session, manager, assignment_id)
        refresh_readiness(change.session, joiner, settings)
        return saved

    saved = change.run(None, apply)
    for key in keys:
        storage.delete(key)
    return ok(saved)


@router.get("/shared/{item_id}/file")
def open_file(
    item_id: uuid.UUID, session: DbSession, actor: CurrentActor, storage: AppStorage
) -> Response:
    item = shared.file_for(session, actor, item_id)
    key, name, kind = item.storage_key or "", item.file_name or "file", item.content_type
    check_rate("download", str(actor.id), DOWNLOADS_PER_HOUR, HOUR)
    session.rollback()
    return _as_download(storage.read(key), name, kind)


def _as_download(content: bytes, name: str, kind: str | None) -> Response:
    """Always saved to disk, never shown as a page of this website."""
    headers = {
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}",
        "Cache-Control": "no-store",
    }
    return Response(content, media_type=kind, headers=headers)


@router.post("/me/tasks/{task_id}/files")
def upload_document(
    task_id: uuid.UUID,
    change: Change,
    content: Annotated[bytes, Depends(own_file)],
    storage: AppStorage,
    settings: AppSettings,
    x_file_name: Annotated[str, Header(min_length=1, max_length=1000)],
    # Which of the papers asked for this is.
    x_document_name: Annotated[str, Header(max_length=1000)] = "",
) -> Envelope[Saved]:
    """The body is the file itself."""
    session, actor = change.session, change.actor
    check_rate("upload", str(actor.id), UPLOADS_PER_HOUR, HOUR)
    file_name = shared.clean_name(unquote(x_file_name))
    wanted = unquote(x_document_name).strip() or None
    content_type = shared.content_type_of(file_name, content)
    key = documents.file_key(task_id, actor, change.key, content)
    details = FileDetails(task_id=task_id, name=file_name, title=wanted or "", key=key)
    documents.step_for(session, actor, task_id, wanted)

    def apply() -> Saved:
        task = documents.step_for(session, actor, task_id, wanted, lock=True)
        saved = documents.add(
            session,
            actor,
            task,
            name=wanted,
            file_name=file_name,
            content_type=content_type,
            size=len(content),
            key=key,
        )
        refresh_readiness(session, task.assignment, settings)
        return saved

    return ok(keep_file(change, storage, key, content, details, apply, documents.is_kept))


@router.delete("/me/files/{item_id}")
def remove_document(item_id: uuid.UUID, change: Change, storage: AppStorage) -> Envelope[Saved]:
    keys: list[str] = []

    def apply() -> Saved:
        saved, key = documents.remove(change.session, change.actor, item_id)
        keys.append(key)
        return saved

    saved = change.run(None, apply)
    for key in keys:
        storage.delete(key)
    return ok(saved)


@router.get("/files/{item_id}")
def open_document(
    item_id: uuid.UUID, session: DbSession, actor: CurrentActor, storage: AppStorage
) -> Response:
    check_rate("download", str(actor.id), DOWNLOADS_PER_HOUR, HOUR)
    item = documents.open_one(session, actor, item_id)
    key, name, kind = item.storage_key, item.file_name, item.content_type
    # Saves the record of who opened it, before the file is handed over.
    session.commit()
    return _as_download(storage.read(key), name, kind)


@router.post("/tasks/{task_id}/materials/link")
def give_link(
    task_id: uuid.UUID, body: MaterialLinkIn, change: Change, settings: AppSettings
) -> Envelope[Saved]:
    """What the plan asks the manager or HR to give this joiner."""

    def apply() -> Saved:
        session, actor = change.session, change.actor
        task = shared.step_to_give(session, actor, task_id, body.title, lock=True)
        url = valid_link(body.url)
        item = shared.add_link(
            session, actor, task.assignment, task, body.title, url, answers=body.title
        )
        refresh_readiness(session, task.assignment, settings)
        return Saved(id=item.id, status="shared")

    return ok(change.run(body, apply))


@router.post("/tasks/{task_id}/materials/file")
def give_file(
    task_id: uuid.UUID,
    change: Change,
    content: Annotated[bytes, Depends(own_file)],
    storage: AppStorage,
    settings: AppSettings,
    x_file_name: Annotated[str, Header(min_length=1, max_length=1000)],
    x_document_name: Annotated[str, Header(min_length=1, max_length=1000)],
) -> Envelope[Saved]:
    """The body is the file itself."""
    session, actor = change.session, change.actor
    check_rate("upload", str(actor.id), UPLOADS_PER_HOUR, HOUR)
    name, title = shared.clean_name(unquote(x_file_name)), unquote(x_document_name).strip()
    content_type = shared.content_type_of(name, content)
    assignment_id = shared.step_to_give(session, actor, task_id, title).assignment_id
    key = shared.file_key(assignment_id, actor, change.key, content)
    details = FileDetails(task_id=task_id, name=name, title=title, key=key)

    def apply() -> Saved:
        task = shared.step_to_give(session, actor, task_id, title, lock=True)
        item = shared.add_file(
            session,
            actor,
            task.assignment,
            task,
            title=title,
            name=name,
            content_type=content_type,
            size=len(content),
            key=key,
            answers=title,
        )
        refresh_readiness(session, task.assignment, settings)
        return Saved(id=item.id, status="shared")

    return ok(keep_file(change, storage, key, content, details, apply, shared.is_kept))


@router.delete("/materials/{item_id}")
def take_back(item_id: uuid.UUID, change: Change, storage: AppStorage) -> Envelope[Saved]:
    keys: list[str] = []

    def apply() -> Saved:
        saved, key = shared.take_back(change.session, change.actor, item_id)
        if key:
            keys.append(key)
        return saved

    saved = change.run(None, apply)
    for key in keys:
        storage.delete(key)
    return ok(saved)


@router.get("/template-files/{file_id}")
def open_template_file(
    file_id: uuid.UUID, session: DbSession, actor: CurrentActor, storage: AppStorage
) -> Response:
    file = template_files.open_one(session, actor, file_id)
    key, name, kind = file.storage_key, file.file_name, file.content_type
    check_rate("download", str(actor.id), DOWNLOADS_PER_HOUR, HOUR)
    session.rollback()
    return _as_download(storage.read(key), name, kind)
