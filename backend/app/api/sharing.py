"""Files and links from the manager to the joiner."""

import uuid
from collections.abc import Iterator
from datetime import timedelta
from typing import Annotated
from urllib.parse import quote, unquote

import httpx
from fastapi import APIRouter, Depends, Header, Request, Response

from app.api.deps import AppSettings, Change, CurrentActor, DbSession
from app.core.access import Actor
from app.core.errors import ForbiddenError, InvalidRequestError, TooLargeError
from app.core.middleware import MAX_UPLOAD_BYTES
from app.core.rate_limit import check_rate
from app.models.enums import UserRole
from app.schemas.common import Envelope, Saved, ok
from app.schemas.joiner import SharedItemOut
from app.schemas.manager import FileDetails, LinksIn
from app.services import shared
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


async def read_file(request: Request, _: Manager) -> bytes:
    """Read only after the person is known, and never more than the limit."""
    content = bytearray()
    async for part in request.stream():
        content += part
        if len(content) > MAX_UPLOAD_BYTES:
            raise TooLargeError("Files can be up to 10 MB. Share a link to a bigger one.")
    if not content:
        raise InvalidRequestError("This file is empty.")
    return bytes(content)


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
    content: Annotated[bytes, Depends(read_file)],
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
    # Frees the database connection while the file is on its way.
    session.rollback()
    storage.save(key, content)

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

    try:
        return ok(change.run(details, apply))
    except Exception:
        # Not saved, so nobody could ever open the copy in storage.
        session.rollback()
        if not shared.is_kept(session, key):
            storage.delete(key)
        raise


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
    # Always saved to disk, never shown as a page of this website.
    headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}"}
    return Response(storage.read(key), media_type=kind, headers=headers)
