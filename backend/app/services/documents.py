"""Files a joiner uploads for a step: papers they were asked for, or their work.

Private: only the joiner and whoever checks the step can open them. For joining papers that is HR,
so the manager and the buddy cannot, and each time someone else opens one it is on record.
"""

import hashlib
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import Actor, Relationship, can_add_files, can_open_files, relationship_to
from app.core.errors import ConflictError, ForbiddenError, InvalidRequestError, NotFoundError
from app.models import JoinerDocument, TaskInstance
from app.models.enums import TaskStatus
from app.schemas.common import Saved
from app.services import audit

# Enough for both sides of every paper, and a stop for one person filling up the storage.
MAX_FILES = 20


def file_key(task_id: uuid.UUID, actor: Actor, request_key: str, content: bytes) -> str:
    """The same for a repeat of the same request, so a retry never leaves a second copy."""
    digest = hashlib.sha256(f"{actor.id}:{request_key}:".encode() + content).hexdigest()
    return f"documents/{task_id}/{digest}"


def step_for(
    session: Session, actor: Actor, task_id: uuid.UUID, name: str | None, *, lock: bool = False
) -> TaskInstance:
    """The joiner's own step, if it still takes files."""
    query = select(TaskInstance).where(TaskInstance.id == task_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    task = session.scalar(query)
    # Same answer for "missing" and "not yours", so ids cannot be probed.
    if task is None or not can_add_files(actor, task):
        raise ForbiddenError("You cannot add files to this step now.")
    if name is not None and name not in task.definition.documents:
        raise InvalidRequestError("Choose one of the documents this step asks for.")
    if task.definition.documents and task.assignment.papers_notice_at is None:
        raise ConflictError("Please read how your documents are used first.")
    if sum(d.deleted_at is None for d in task.documents) >= MAX_FILES:
        raise ConflictError(f"A step can have up to {MAX_FILES} files. Remove one first.")
    return task


def add(
    session: Session,
    actor: Actor,
    task: TaskInstance,
    *,
    name: str | None,
    file_name: str,
    content_type: str,
    size: int,
    key: str,
) -> Saved:
    item = JoinerDocument(
        name=name,
        storage_key=key,
        file_name=file_name,
        content_type=content_type,
        size_bytes=size,
    )
    before = task.status
    task.documents.append(item)
    # Sending the first paper is starting the step.
    task.status = TaskStatus.IN_PROGRESS
    session.flush()
    # A file name can say something private, so the log leaves it out.
    after = {"item": str(item.id), "status": task.status.value}
    audit.record(
        session, actor, "task", task.id, "add_file", before={"status": before.value}, after=after
    )
    return Saved(id=item.id, status="uploaded")


def is_kept(session: Session, key: str) -> bool:
    query = select(JoinerDocument.id).where(JoinerDocument.storage_key == key)
    return session.scalar(query) is not None


def _find(
    session: Session, item_id: uuid.UUID, *, lock: bool
) -> tuple[JoinerDocument, TaskInstance]:
    query = select(JoinerDocument).where(JoinerDocument.id == item_id)
    item = session.scalar(query.with_for_update() if lock else query)
    task = session.get(TaskInstance, item.task_id) if item else None
    if item is None or task is None:
        raise NotFoundError("That file was not found.")
    return item, task


def remove(session: Session, actor: Actor, item_id: uuid.UUID) -> tuple[Saved, str]:
    """Also returns where the file is kept, so it can be deleted once this is saved."""
    item, task = _find(session, item_id, lock=True)
    if relationship_to(actor, task.assignment) is not Relationship.JOINER:
        raise NotFoundError("That file was not found.")
    if not can_add_files(actor, task):
        raise ConflictError("This was already sent, so its files cannot be changed.")
    if item.deleted_at is not None:
        raise ConflictError("This file was already deleted.")
    key = item.storage_key
    audit.record(session, actor, "task", task.id, "remove_file", before={"item": str(item.id)})
    session.delete(item)
    session.flush()
    session.expire_all()
    return Saved(id=item_id, status="removed"), key


def open_one(session: Session, actor: Actor, item_id: uuid.UUID) -> JoinerDocument:
    item, task = _find(session, item_id, lock=False)
    if not can_open_files(actor, task):
        raise NotFoundError("That file was not found.")
    if item.deleted_at is not None:
        raise NotFoundError("This file was deleted, because it is no longer needed.")
    if relationship_to(actor, task.assignment) is not Relationship.JOINER:
        audit.record(session, actor, "task", task.id, "open_file", after={"item": str(item.id)})
    return item
