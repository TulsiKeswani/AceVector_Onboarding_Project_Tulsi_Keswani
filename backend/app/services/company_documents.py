"""Documents that are the same for every role. HR adds each one once.

Every joiner has them under Resources from that moment, whichever plan they follow. Someone who
joins later also finds them on the step they belong to. Running plans are not touched.
"""

import hashlib
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import ConflictError, ForbiddenError, InvalidRequestError, NotFoundError
from app.core.settings import get_settings
from app.models import CompanyDocument, OnboardingAssignment, TaskInstance, TemplateTask, User
from app.models.enums import UserRole
from app.schemas.common import Saved
from app.schemas.hr import CompanyDocumentsOut, CompanyStepOut, HrCompanyDocumentOut
from app.schemas.joiner import CompanyDocumentOut
from app.services import audit
from app.services.template_drafts import company_steps, published_tasks

# Enough for any company, and a stop for one person filling up the storage.
MAX_DOCUMENTS = 50


def hr_only(actor: Actor) -> None:
    if actor.role != UserRole.HR:
        raise ForbiddenError("Only HR can change documents for every role.")


def file_key(actor: Actor, request_key: str, content: bytes) -> str:
    """The same for a repeat of the same request, so a retry never leaves a second copy."""
    digest = hashlib.sha256(f"{actor.id}:{request_key}:".encode() + content).hexdigest()
    return f"company/{digest}"


def is_kept(session: Session, key: str) -> bool:
    query = select(CompanyDocument.id).where(CompanyDocument.storage_key == key)
    return session.scalar(query) is not None


def _steps(session: Session) -> list[TemplateTask]:
    """Steps that joiners of most roles get. A check-in is a form, so nothing belongs there."""
    found = [t for t in company_steps(published_tasks(session)) if t.survey_checkpoint is None]
    return sorted(found, key=lambda t: (t.due_day, t.position))


def _all(session: Session) -> list[CompanyDocument]:
    return list(
        session.scalars(select(CompanyDocument).order_by(func.lower(CompanyDocument.title)))
    )


def for_hr(session: Session, actor: Actor) -> CompanyDocumentsOut:
    hr_only(actor)
    steps = _steps(session)
    titles = {t.key: t.title for t in steps}
    people = {
        person_id: name
        for person_id, name in session.execute(
            select(User.id, User.full_name).where(
                User.id.in_(select(CompanyDocument.changed_by).distinct())
            )
        )
    }
    return CompanyDocumentsOut(
        documents=[
            HrCompanyDocumentOut(
                id=d.id,
                title=d.title,
                url=d.url,
                file_name=d.file_name,
                size_bytes=d.size_bytes,
                changed_at=d.changed_at,
                changed_by=people[d.changed_by],
                step_title=titles.get(d.step_key) if d.step_key else None,
            )
            for d in _all(session)
        ],
        steps=[CompanyStepOut(key=t.key, title=t.title) for t in steps],
        can_add_files=get_settings().can_store_files,
    )


def for_joiner(session: Session, actor: Actor) -> list[CompanyDocumentOut]:
    """All of them, with the step of the joiner's own plan that each one belongs to."""
    documents = _all(session)
    rows = session.execute(
        select(
            TemplateTask.key, TaskInstance.id, TemplateTask.title, OnboardingAssignment.created_at
        )
        .join(TaskInstance, TaskInstance.template_task_id == TemplateTask.id)
        .join(OnboardingAssignment, OnboardingAssignment.id == TaskInstance.assignment_id)
        .where(
            OnboardingAssignment.employee_id == actor.id,
            TemplateTask.key.in_({d.step_key for d in documents if d.step_key}),
        )
        .order_by(OnboardingAssignment.created_at)
    )
    # The latest plan wins, for someone who has had two.
    steps = {key: (task_id, title, planned) for key, task_id, title, planned in rows}
    found = []
    for d in documents:
        task_id, title, planned = steps.get(d.step_key or "", (None, None, None))
        found.append(
            CompanyDocumentOut(
                id=d.id,
                title=d.title,
                url=d.url,
                file_name=d.file_name,
                size_bytes=d.size_bytes,
                changed_at=d.changed_at,
                step_title=title,
                # A plan that was already running keeps its steps as they were.
                task_id=task_id if planned is not None and d.created_at <= planned else None,
            )
        )
    return found


def check_new(session: Session, actor: Actor, title: str, step_key: str | None) -> None:
    hr_only(actor)
    if len(title) < 2 or len(title) > 100:
        raise InvalidRequestError("Give the document a name of 2 to 100 letters.")
    if session.scalar(
        select(CompanyDocument.id).where(func.lower(CompanyDocument.title) == title.lower())
    ):
        raise ConflictError(f"There is already a document called “{title}”. Replace that one.")
    if (session.scalar(select(func.count(CompanyDocument.id))) or 0) >= MAX_DOCUMENTS:
        raise ConflictError(f"There can be up to {MAX_DOCUMENTS} documents for every role.")
    if step_key is not None and step_key not in {t.key for t in _steps(session)}:
        raise InvalidRequestError("Choose a step that every joiner gets.")


def add(
    session: Session, actor: Actor, title: str, step_key: str | None, content: Mapping[str, object]
) -> Saved:
    """`content` is either a link, or a file that is already in storage."""
    # One at a time, so two people cannot add the same name at once.
    session.execute(select(func.pg_advisory_xact_lock(func.hashtext("company_documents"))))
    check_new(session, actor, title, step_key)
    document = CompanyDocument(title=title, step_key=step_key, changed_by=actor.id, **content)
    session.add(document)
    session.flush()
    after = {"title": title, "step": step_key}
    audit.record(session, actor, "company_document", document.id, "add", after=after)
    return Saved(id=document.id, status="added")


def _one(session: Session, document_id: uuid.UUID, *, lock: bool = False) -> CompanyDocument:
    query = select(CompanyDocument).where(CompanyDocument.id == document_id)
    document = session.scalar(query.with_for_update() if lock else query)
    if document is None:
        raise NotFoundError("That document was removed. Please refresh.")
    return document


def check_replace(session: Session, actor: Actor, document_id: uuid.UUID) -> None:
    hr_only(actor)
    _one(session, document_id)


def replace(
    session: Session, actor: Actor, document_id: uuid.UUID, content: Mapping[str, object]
) -> tuple[Saved, str | None]:
    """The new version, for everyone at once. Also gives the old file, which nobody needs now."""
    hr_only(actor)
    document = _one(session, document_id, lock=True)
    old = document.storage_key
    empty = dict.fromkeys(("url", "storage_key", "file_name", "content_type", "size_bytes"))
    for name, value in {**empty, **content}.items():
        setattr(document, name, value)
    document.changed_by, document.changed_at = actor.id, datetime.now(UTC)
    after = {"title": document.title}
    audit.record(session, actor, "company_document", document.id, "replace", after=after)
    return Saved(id=document.id, status="replaced"), old


def remove(session: Session, actor: Actor, document_id: uuid.UUID) -> tuple[Saved, str | None]:
    hr_only(actor)
    document = _one(session, document_id, lock=True)
    before = {"title": document.title, "step": document.step_key}
    audit.record(session, actor, "company_document", document.id, "remove", before=before)
    session.delete(document)
    return Saved(id=document_id, status="removed"), document.storage_key


def open_file(session: Session, document_id: uuid.UUID) -> CompanyDocument:
    """Anyone who is signed in, as these are for the whole company."""
    document = _one(session, document_id)
    if document.storage_key is None:
        raise NotFoundError("That document is a link, not a file.")
    return document
