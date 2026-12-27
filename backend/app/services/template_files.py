"""Files added to a plan once, for every joiner who gets the step."""

import hashlib
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import ConflictError, NotFoundError
from app.models import OnboardingAssignment, RaciTemplate, TaskInstance, TemplateFile, TemplateTask
from app.models.enums import UserRole
from app.schemas.common import Saved
from app.services import audit
from app.services.templates import editable_template

# Enough for any plan, and a stop for one person filling up the storage.
MAX_FILES = 60


def file_key(key: str, actor: Actor, request_key: str, content: bytes) -> str:
    """The same for a repeat of the same request, so a retry never leaves a second copy."""
    digest = hashlib.sha256(f"{actor.id}:{request_key}:".encode() + content).hexdigest()
    return f"templates/{hashlib.sha256(key.encode()).hexdigest()[:16]}/{digest}"


def plan_for(session: Session, actor: Actor, key: str, *, lock: bool = False) -> RaciTemplate:
    template = editable_template(session, actor, key, lock=lock)
    count = select(func.count()).where(TemplateFile.template_id == template.id)
    if (session.scalar(count) or 0) >= MAX_FILES:
        raise ConflictError(f"A plan can have up to {MAX_FILES} files. Use links for the rest.")
    return template


def add(
    session: Session,
    actor: Actor,
    template: RaciTemplate,
    *,
    file_name: str,
    content_type: str,
    size: int,
    key: str,
) -> Saved:
    file = TemplateFile(
        template_id=template.id,
        storage_key=key,
        file_name=file_name,
        content_type=content_type,
        size_bytes=size,
    )
    session.add(file)
    session.flush()
    after = {"file": str(file.id)}
    audit.record(session, actor, "template", template.id, "add_file", after=after)
    return Saved(id=file.id, status="uploaded")


def is_kept(session: Session, key: str) -> bool:
    query = select(TemplateFile.id).where(TemplateFile.storage_key == key)
    return session.scalar(query) is not None


def open_one(session: Session, actor: Actor, file_id: uuid.UUID) -> TemplateFile:
    """HR, whoever is writing the plan, and a joiner and manager whose own plan has it."""
    file = session.get(TemplateFile, file_id)
    if file is not None and (
        actor.role == UserRole.HR
        or _writes_it(session, actor, file)
        or _has_it(session, actor, file)
    ):
        return file
    # Same answer for "missing" and "not yours", so ids cannot be probed.
    raise NotFoundError("That file was not found.")


def _writes_it(session: Session, actor: Actor, file: TemplateFile) -> bool:
    """The company's steps bring their files along into every plan."""
    in_a_step = select(TemplateTask.template_id).where(
        TemplateTask.materials.contains([{"file_id": str(file.id)}])
    )
    query = select(RaciTemplate.id).where(
        RaciTemplate.manager_id == actor.id,
        or_(RaciTemplate.id == file.template_id, RaciTemplate.id.in_(in_a_step)),
    )
    return session.scalar(query.limit(1)) is not None


def _has_it(session: Session, actor: Actor, file: TemplateFile) -> bool:
    query = (
        select(TaskInstance.id)
        .join(TaskInstance.definition)
        .join(TaskInstance.assignment)
        .where(
            TemplateTask.materials.contains([{"file_id": str(file.id)}]),
            or_(
                OnboardingAssignment.employee_id == actor.id,
                OnboardingAssignment.manager_id == actor.id,
            ),
        )
        .limit(1)
    )
    return session.scalar(query) is not None
