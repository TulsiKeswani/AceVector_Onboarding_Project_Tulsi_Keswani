"""A plan for a role the company has not had before: drafted by HR or a manager, published by HR."""

import re
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import ConflictError, ForbiddenError, InvalidRequestError
from app.models import Department, RaciTemplate, TemplateDecline, TemplateFile, TemplateTask
from app.models.enums import TemplateStatus, UserRole
from app.schemas.common import Saved
from app.schemas.hr import HandOverIn, NewTemplateIn, TemplateRoleIn
from app.services import audit
from app.services.provisioning import active_manager
from app.services.templates import ROLE_STEP, current_tasks, editable_template, find_template

_COPIED = (
    "key title summary steps phase responsible accountable due_day requires_review is_compliance "
    "materials needs_session documents survey_checkpoint consulted informed resource_id"
).split()


def _hr_only(actor: Actor) -> None:
    if actor.role != UserRole.HR:
        raise ForbiddenError("Only HR can do this.")


def published_tasks(session: Session) -> list[TemplateTask]:
    """Every step in use now, oldest plan first."""
    return list(
        session.scalars(
            select(TemplateTask)
            .join(TemplateTask.template)
            .where(
                TemplateTask.retired_at.is_(None),
                RaciTemplate.status == TemplateStatus.PUBLISHED,
            )
            .order_by(TemplateTask.position, TemplateTask.created_at, TemplateTask.id)
        )
    )


def company_steps(tasks: list[TemplateTask]) -> list[TemplateTask]:
    """The steps most published plans share word for word, so they are not about one role."""
    plans = len({t.template_id for t in tasks})
    same: dict[tuple[str, str, str], list[TemplateTask]] = {}
    for task in tasks:
        if not task.key.startswith(ROLE_STEP):
            same.setdefault((task.key, task.title, task.summary), []).append(task)
    return [found[-1] for found in same.values() if len(found) > 1 and 2 * len(found) > plans]


def _new_key(session: Session, designation: str) -> str:
    key = re.sub(r"[^a-z0-9]+", "_", designation.lower()).strip("_")[:50] or "role"
    if session.scalar(select(RaciTemplate.id).where(RaciTemplate.key == key)):
        return f"{key}_{uuid.uuid4().hex[:8]}"
    return key


def _check_role(session: Session, body: TemplateRoleIn, current: RaciTemplate | None) -> None:
    if session.get(Department, body.department_id) is None:
        raise InvalidRequestError("Choose an existing department.")
    same = session.scalar(
        select(RaciTemplate).where(
            func.lower(RaciTemplate.designation) == func.lower(body.designation)
        )
    )
    if same is not None and same is not current:
        kind = "plan" if same.status == TemplateStatus.PUBLISHED else "draft"
        raise ConflictError(f"There is already a {kind} for {same.designation}.")


def create(session: Session, actor: Actor, body: NewTemplateIn) -> Saved:
    """A draft that starts with what every new joiner gets, such as mandatory training."""
    _hr_only(actor)
    _check_role(session, body, None)
    template = RaciTemplate(
        key=_new_key(session, body.designation),
        designation=body.designation,
        department_id=body.department_id,
        brief=body.brief,
        status=TemplateStatus.DRAFT,
    )
    session.add(template)
    session.flush()
    shared = sorted(company_steps(published_tasks(session)), key=lambda t: (t.due_day, t.position))
    for position, task in enumerate(shared, start=1):
        copied = {name: getattr(task, name) for name in _COPIED}
        session.add(TemplateTask(**copied, template_id=template.id, position=position))
    after = {"role": template.designation, "company_steps": len(shared)}
    audit.record(session, actor, "template", template.id, "create", after=after)
    if body.hand_over is not None:
        _give(session, actor, template, body.hand_over)
    return Saved(id=template.id, status=template.status.value)


def _draft(session: Session, actor: Actor, key: str) -> RaciTemplate:
    _hr_only(actor)
    template = find_template(session, actor, key, lock=True)
    if template.status == TemplateStatus.PUBLISHED:
        raise ConflictError("This plan is already published.")
    return template


def change_role(session: Session, actor: Actor, key: str, body: TemplateRoleIn) -> Saved:
    template = _draft(session, actor, key)
    _check_role(session, body, template)
    before = {"role": template.designation}
    for name, value in body.model_dump().items():
        setattr(template, name, value)
    after = {"role": template.designation}
    audit.record(session, actor, "template", template.id, "edit", before=before, after=after)
    return Saved(id=template.id, status="saved")


def _give(session: Session, actor: Actor, template: RaciTemplate, body: HandOverIn) -> None:
    manager = active_manager(session, body.manager_id)
    before = {"manager_id": str(template.manager_id) if template.manager_id else None}
    template.manager_id, template.note = manager.id, body.note
    template.status = TemplateStatus.WITH_MANAGER
    audit.record(
        session,
        actor,
        "template",
        template.id,
        "hand_over",
        before=before,
        after={"manager_id": str(manager.id)},
    )
    session.flush()


def hand_over(session: Session, actor: Actor, key: str, body: HandOverIn) -> Saved:
    template = _draft(session, actor, key)
    if template.status == TemplateStatus.WITH_MANAGER and template.manager_id == body.manager_id:
        raise ConflictError("This manager already has the draft.")
    _give(session, actor, template, body)
    return Saved(id=template.id, status=template.status.value)


def take_back(session: Session, actor: Actor, key: str) -> Saved:
    """HR carries on with whatever the manager has done so far."""
    template = _draft(session, actor, key)
    if template.status != TemplateStatus.WITH_MANAGER:
        raise ConflictError("You already have this draft.")
    before = {"manager_id": str(template.manager_id)}
    template.status, template.manager_id, template.note = TemplateStatus.DRAFT, None, None
    audit.record(session, actor, "template", template.id, "take_back", before=before)
    return Saved(id=template.id, status=template.status.value)


def send_back(session: Session, actor: Actor, key: str, note: str | None) -> Saved:
    """The manager has finished. HR reads it and decides whether to publish."""
    template = editable_template(session, actor, key)
    if template.status != TemplateStatus.WITH_MANAGER:
        raise ConflictError("Only the manager who has a draft can send it to HR.")
    if not any(t.key.startswith(ROLE_STEP) for t in current_tasks(session, template)):
        raise InvalidRequestError("Add at least one step for this role before you send it.")
    template.status, template.note = TemplateStatus.RETURNED, note
    audit.record(session, actor, "template", template.id, "send_back")
    return Saved(id=template.id, status=template.status.value)


def decline(session: Session, actor: Actor, key: str, note: str) -> Saved:
    """The manager cannot write it. HR reads why and asks someone else.

    Steps they already added stay, and they no longer see the draft.
    """
    template = editable_template(session, actor, key)
    if template.status != TemplateStatus.WITH_MANAGER:
        raise ConflictError("Only the manager who has a draft can say they cannot write it.")
    # The database clock stands still inside a transaction, so the time is set here.
    session.add(
        TemplateDecline(
            template_id=template.id, manager_id=actor.id, note=note, created_at=datetime.now(UTC)
        )
    )
    template.status, template.manager_id, template.note = TemplateStatus.DECLINED, None, None
    # Why they cannot is between them and HR, so it stays out of the audit log.
    audit.record(session, actor, "template", template.id, "decline")
    return Saved(id=template.id, status=template.status.value)


def publish(session: Session, actor: Actor, key: str) -> Saved:
    template = _draft(session, actor, key)
    if template.status == TemplateStatus.WITH_MANAGER:
        raise ConflictError("A manager has this draft now. Take it back to publish it.")
    tasks = current_tasks(session, template)
    if not any(t.key.startswith(ROLE_STEP) for t in tasks):
        raise InvalidRequestError("Add at least one step for this role before you publish.")
    template.status, template.note = TemplateStatus.PUBLISHED, None
    after = {"role": template.designation, "steps": len(tasks)}
    audit.record(session, actor, "template", template.id, "publish", after=after)
    return Saved(id=template.id, status=template.status.value)


def discard(session: Session, actor: Actor, key: str) -> tuple[Saved, list[str]]:
    """No joiner has ever had a draft, so nothing else depends on it.

    Also returns where its files are kept, so they can be deleted once this is saved.
    """
    template = _draft(session, actor, key)
    if template.status == TemplateStatus.WITH_MANAGER:
        raise ConflictError("A manager has this draft now. Take it back to discard it.")
    before = {"role": template.designation}
    audit.record(session, actor, "template", template.id, "discard", before=before)
    session.execute(delete(TemplateTask).where(TemplateTask.template_id == template.id))
    files = select(TemplateFile.storage_key).where(TemplateFile.template_id == template.id)
    keys = list(session.scalars(files))
    session.execute(delete(TemplateFile).where(TemplateFile.template_id == template.id))
    session.delete(template)
    session.flush()
    return Saved(id=template.id, status="discarded"), keys
