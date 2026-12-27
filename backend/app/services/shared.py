"""Files and links given to a joiner, for one step or for the whole plan.

The manager may share anything. HR gives what the plan asks HR for, which only the joiner and HR
can open. The joiner, their manager and HR can open the rest. Files stay in private storage and
are only handed out by the API after that check.
"""

import hashlib
import io
import uuid
import zipfile
from pathlib import PurePath

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.access import (
    Actor,
    TaskAction,
    allowed_task_actions,
    can_give,
    can_open_shared,
    can_view_task,
)
from app.core.errors import ConflictError, ForbiddenError, InvalidRequestError, NotFoundError
from app.models import OnboardingAssignment, SharedItem, TaskInstance
from app.models.enums import SharedKind
from app.schemas.common import Saved
from app.schemas.joiner import SharedItemOut
from app.services import audit
from app.services.journey import own_assignment, shared_out

# Enough for any plan, and a stop for one person filling up the storage.
MAX_ITEMS = 40

_OFFICE = "application/vnd.openxmlformats-officedocument"
# Each Office file is a zip that holds a folder named after its program.
_OFFICE_KINDS = {
    ".docx": ("word/", f"{_OFFICE}.wordprocessingml.document"),
    ".pptx": ("ppt/", f"{_OFFICE}.presentationml.presentation"),
    ".xlsx": ("xl/", f"{_OFFICE}.spreadsheetml.sheet"),
}
_SIMPLE_KINDS = {
    ".pdf": (b"%PDF-", "application/pdf"),
    ".png": (b"\x89PNG\r\n\x1a\n", "image/png"),
    ".jpg": (b"\xff\xd8\xff", "image/jpeg"),
    ".jpeg": (b"\xff\xd8\xff", "image/jpeg"),
}
_WRONG_KIND = "Choose a PDF, Word, PowerPoint, Excel, PNG or JPG file."


def clean_name(value: str) -> str:
    """The name alone: no folders and nothing that could break a header."""
    name = PurePath(value.replace("\\", "/")).name
    name = "".join(c for c in name if c.isprintable()).strip()
    if not name:
        raise InvalidRequestError("The file needs a name.")
    stem, dot, ending = name.rpartition(".")
    return f"{stem[:180]}{dot}{ending[:10]}" if stem else name[:190]


def _is_office(content: bytes, folder: str) -> bool:
    """Reads only the list of parts, so a file that unpacks to something huge does no harm."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as parts:
            names = parts.namelist()
    except (zipfile.BadZipFile, ValueError, NotImplementedError):
        return False
    has_macros = any(n.lower().endswith("vbaproject.bin") for n in names)
    return (
        "[Content_Types].xml" in names
        and not has_macros
        and any(n.startswith(folder) for n in names)
    )


def content_type_of(name: str, content: bytes) -> str:
    """Checked against the file itself, as a name can say anything."""
    ending = PurePath(name).suffix.lower()
    if ending in _SIMPLE_KINDS:
        start, kind = _SIMPLE_KINDS[ending]
        if content.startswith(start):
            return kind
    elif ending in _OFFICE_KINDS:
        folder, kind = _OFFICE_KINDS[ending]
        if _is_office(content, folder):
            return kind
    raise InvalidRequestError(_WRONG_KIND)


def step_of(
    actor: Actor, assignment: OnboardingAssignment, task_id: uuid.UUID | None
) -> TaskInstance | None:
    """The step to share on, if any. Closed steps and other people's take nothing."""
    if task_id is None:
        return None
    task = next((t for t in assignment.tasks if t.id == task_id), None)
    if task is None or not can_view_task(actor, task):
        raise ForbiddenError("This task is not available to you.")
    if TaskAction.ATTACH_LINK not in allowed_task_actions(actor, task):
        raise ForbiddenError("You cannot share files or links on this step.")
    return task


def step_to_give(
    session: Session, actor: Actor, task_id: uuid.UUID, title: str, *, lock: bool = False
) -> TaskInstance:
    """The step, if the plan asks this person for this thing."""
    query = select(TaskInstance).where(TaskInstance.id == task_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    task = session.scalar(query)
    # Same answer for "missing" and "not yours", so ids cannot be probed.
    if task is None or not can_give(actor, task, title):
        raise ForbiddenError("The plan does not ask you for this now.")
    check_room(session, task.assignment_id)
    return task


def take_back(session: Session, actor: Actor, item_id: uuid.UUID) -> tuple[Saved, str | None]:
    """Undoes a mistake. The thing is then asked for again."""
    item = session.get(SharedItem, item_id)
    task = session.get(TaskInstance, item.task_id) if item and item.task_id else None
    if item is None or task is None or not can_give(actor, task, item.answers or ""):
        raise NotFoundError("That was already removed.")
    return remove(session, actor, task.assignment, item_id)


def check_room(session: Session, assignment_id: uuid.UUID, adding: int = 1) -> None:
    query = select(func.count()).where(SharedItem.assignment_id == assignment_id)
    if (session.scalar(query) or 0) + adding > MAX_ITEMS:
        raise ConflictError(
            f"A joiner can have up to {MAX_ITEMS} files and links. Remove some first."
        )


def _add(
    session: Session,
    actor: Actor,
    assignment: OnboardingAssignment,
    task: TaskInstance | None,
    item: SharedItem,
) -> SharedItem:
    item.assignment_id = assignment.id
    item.shared_by = actor.id
    if task is None:
        session.add(item)
    else:
        task.shared.append(item)
    session.flush()
    # The name may say something private, so the log only says what kind of thing it was.
    kind = "link" if item.kind == SharedKind.LINK else "file"
    entity = ("task", task.id, "attach") if task else ("assignment", assignment.id, "share")
    audit.record(
        session, actor, entity[0], entity[1], f"{entity[2]}_{kind}", after={"item": str(item.id)}
    )
    return item


def add_link(
    session: Session,
    actor: Actor,
    assignment: OnboardingAssignment,
    task: TaskInstance | None,
    title: str,
    url: str,
    answers: str | None = None,
) -> SharedItem:
    check_room(session, assignment.id)
    item = SharedItem(kind=SharedKind.LINK, title=title, url=url, answers=answers)
    return _add(session, actor, assignment, task, item)


def file_key(assignment_id: uuid.UUID, actor: Actor, request_key: str, content: bytes) -> str:
    """The same for a repeat of the same request, so a retry never leaves a second copy."""
    digest = hashlib.sha256(f"{actor.id}:{request_key}:".encode() + content).hexdigest()
    return f"joiners/{assignment_id}/{digest}"


def add_file(
    session: Session,
    actor: Actor,
    assignment: OnboardingAssignment,
    task: TaskInstance | None,
    *,
    title: str,
    name: str,
    content_type: str,
    size: int,
    key: str,
    answers: str | None = None,
) -> SharedItem:
    check_room(session, assignment.id)
    item = SharedItem(
        kind=SharedKind.FILE,
        title=title,
        answers=answers,
        storage_key=key,
        file_name=name,
        content_type=content_type,
        size_bytes=size,
    )
    return _add(session, actor, assignment, task, item)


def is_kept(session: Session, key: str) -> bool:
    return session.scalar(select(SharedItem.id).where(SharedItem.storage_key == key)) is not None


def file_for(session: Session, actor: Actor, item_id: uuid.UUID) -> SharedItem:
    """The file, if this person may open it."""
    item = session.get(SharedItem, item_id)
    assignment = session.get(OnboardingAssignment, item.assignment_id) if item else None
    task = session.get(TaskInstance, item.task_id) if item and item.task_id else None
    if (
        item is None
        or assignment is None
        or item.kind != SharedKind.FILE
        or not can_open_shared(actor, assignment, task, item)
    ):
        # Same answer for "missing" and "not yours", so ids cannot be probed.
        raise NotFoundError("That file was not found.")
    return item


def remove(
    session: Session, actor: Actor, assignment: OnboardingAssignment, item_id: uuid.UUID
) -> tuple[Saved, str | None]:
    """Also returns where the file is kept, so it can be deleted once this is saved."""
    item = session.scalar(
        select(SharedItem)
        .where(SharedItem.id == item_id, SharedItem.assignment_id == assignment.id)
        .with_for_update()
    )
    task = session.get(TaskInstance, item.task_id) if item and item.task_id else None
    if item is None or not can_open_shared(actor, assignment, task, item):
        raise NotFoundError("That was already removed.")
    key = item.storage_key
    entity = ("task", item.task_id) if item.task_id else ("assignment", assignment.id)
    audit.record(
        session, actor, entity[0], entity[1], "remove_shared", before={"item": str(item.id)}
    )
    session.delete(item)
    session.flush()
    session.expire_all()
    return Saved(id=item_id, status="removed"), key


def items_of(
    session: Session, actor: Actor, assignment: OnboardingAssignment
) -> list[SharedItemOut]:
    """Newest first."""
    tasks = {t.id: t for t in assignment.tasks}
    query = select(SharedItem).where(SharedItem.assignment_id == assignment.id)
    found = []
    for item in session.scalars(query.order_by(SharedItem.created_at.desc(), SharedItem.id)):
        task = tasks.get(item.task_id) if item.task_id else None
        if can_open_shared(actor, assignment, task, item):
            found.append(shared_out(item, task.definition.title if task else None))
    return found


def own_items(session: Session, actor: Actor) -> list[SharedItemOut]:
    return items_of(session, actor, own_assignment(session, actor))
