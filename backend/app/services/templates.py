"""The fixed plan for each role. HR may change what future joiners get, never a running plan.

A hiring manager may fill in the draft HR asked them for, and nothing else."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import Select, func, select, update
from sqlalchemy.orm import Session, joinedload

from app.core.access import Actor
from app.core.errors import ConflictError, InvalidRequestError, NotFoundError
from app.core.settings import get_settings
from app.models import (
    OnboardingAssignment,
    RaciTemplate,
    TemplateDecline,
    TemplateFile,
    TemplateTask,
    User,
)
from app.models.enums import AssignmentStatus, Phase, TaskParty, TemplateStatus, UserRole
from app.schemas.common import Saved
from app.schemas.hr import (
    Material,
    TemplateDeclineOut,
    TemplateOut,
    TemplateSummaryOut,
    TemplateTaskIn,
    TemplateTaskOut,
)
from app.services import audit
from app.services.tasks import valid_link

MAX_STEPS = 60
# Steps written for one role. The rest are the ones every new joiner gets.
ROLE_STEP = "custom_"


def phase_of(due_day: int) -> Phase:
    if due_day < 1:
        return Phase.PRE_JOINING
    return Phase.ONBOARDING if due_day <= 30 else Phase.POST_ONBOARDING


def _visible(actor: Actor) -> Select[RaciTemplate]:
    """HR sees every template. A manager sees only the ones HR handed to them."""
    query = select(RaciTemplate)
    return query if actor.role == UserRole.HR else query.where(RaciTemplate.manager_id == actor.id)


def list_templates(session: Session, actor: Actor) -> list[TemplateSummaryOut]:
    counts = session.execute(
        select(TemplateTask.template_id, func.count())
        .where(TemplateTask.retired_at.is_(None))
        .group_by(TemplateTask.template_id)
    )
    steps = {template_id: count for template_id, count in counts}
    joiners = _joiners(session)
    return [
        _summary(t, steps.get(t.id, 0), joiners.get(t.id, 0))
        for t in session.scalars(
            _visible(actor)
            .options(joinedload(RaciTemplate.department), joinedload(RaciTemplate.manager))
            .order_by(RaciTemplate.designation)
        )
    ]


def _summary(template: RaciTemplate, steps: int, joiners: int) -> TemplateSummaryOut:
    return TemplateSummaryOut(
        id=template.id,
        key=template.key,
        designation=template.designation,
        status=template.status,
        department_name=template.department.name if template.department else None,
        manager_name=template.manager.full_name if template.manager else None,
        steps=steps,
        joiners=joiners,
    )


def _joiners(session: Session) -> dict[uuid.UUID, int]:
    query = (
        select(OnboardingAssignment.template_id, func.count())
        .where(OnboardingAssignment.status == AssignmentStatus.ACTIVE)
        .group_by(OnboardingAssignment.template_id)
    )
    return {template_id: count for template_id, count in session.execute(query)}


def find_template(session: Session, actor: Actor, key: str, *, lock: bool = False) -> RaciTemplate:
    query = _visible(actor).where(RaciTemplate.key == key)
    template = session.scalar(query.with_for_update() if lock else query)
    if template is None:
        raise NotFoundError("That template was not found.")
    return template


def _can_edit(actor: Actor, template: RaciTemplate) -> bool:
    """One person holds a draft at a time, so two people never overwrite each other."""
    with_manager = template.status == TemplateStatus.WITH_MANAGER
    if actor.role == UserRole.HR:
        return not with_manager
    return with_manager and template.manager_id == actor.id


def editable_template(
    session: Session, actor: Actor, key: str, *, lock: bool = True
) -> RaciTemplate:
    template = find_template(session, actor, key, lock=lock)
    if _can_edit(actor, template):
        return template
    if actor.role == UserRole.HR:
        raise ConflictError("A manager has this draft now. Take it back to change it.")
    raise ConflictError("HR has this plan now, so you can no longer change it.")


def _can_change_step(actor: Actor, task: TemplateTask) -> bool:
    """The company's own steps, such as mandatory training, are HR's to change."""
    return actor.role == UserRole.HR or task.key.startswith(ROLE_STEP)


def _can_remove(actor: Actor, template: RaciTemplate, task: TemplateTask) -> bool:
    return (
        template.status != TemplateStatus.PUBLISHED
        and task.survey_checkpoint is None
        and _can_change_step(actor, task)
    )


def _task_out(actor: Actor, template: RaciTemplate, task: TemplateTask) -> TemplateTaskOut:
    can_edit = _can_edit(actor, template)
    return TemplateTaskOut(
        id=task.id,
        title=task.title,
        summary=task.summary,
        steps=task.steps,
        phase=task.phase,
        due_day=task.due_day,
        responsible=task.responsible,
        accountable=task.accountable,
        consulted=[TaskParty(p) for p in task.consulted],
        informed=[TaskParty(p) for p in task.informed],
        requires_review=task.requires_review,
        is_compliance=task.is_compliance,
        materials=[Material.model_validate(m) for m in task.materials],
        needs_session=task.needs_session,
        documents=task.documents,
        survey_checkpoint=task.survey_checkpoint,
        guide=task.resource.title if task.resource else None,
        for_role=task.key.startswith(ROLE_STEP),
        can_edit=can_edit and _can_change_step(actor, task),
        can_remove=can_edit and _can_remove(actor, template, task),
    )


def current_tasks(session: Session, template: RaciTemplate) -> list[TemplateTask]:
    query = (
        select(TemplateTask)
        .where(TemplateTask.template_id == template.id, TemplateTask.retired_at.is_(None))
        .options(joinedload(TemplateTask.resource))
        .order_by(TemplateTask.position, TemplateTask.due_day)
    )
    return list(session.scalars(query))


def _declines(session: Session, actor: Actor, template: RaciTemplate) -> list[TemplateDeclineOut]:
    if actor.role != UserRole.HR:
        return []
    rows = session.execute(
        select(TemplateDecline, User.full_name)
        .join(User, User.id == TemplateDecline.manager_id)
        .where(TemplateDecline.template_id == template.id)
        .order_by(TemplateDecline.created_at.desc())
    )
    return [
        TemplateDeclineOut(manager_name=name, note=d.note, created_at=d.created_at)
        for d, name in rows
    ]


def get_template(session: Session, actor: Actor, key: str) -> TemplateOut:
    template = find_template(session, actor, key)
    tasks = current_tasks(session, template)
    return TemplateOut(
        **dict(_summary(template, len(tasks), _joiners(session).get(template.id, 0))),
        department_id=template.department_id,
        manager_id=template.manager_id,
        brief=template.brief,
        note=template.note,
        declines=_declines(session, actor, template),
        role_steps=sum(t.key.startswith(ROLE_STEP) for t in tasks),
        can_edit=_can_edit(actor, template),
        can_add_files=get_settings().can_store_files,
        tasks=[_task_out(actor, template, t) for t in tasks],
    )


def _check_mandatory(actor: Actor, body: TemplateTaskIn) -> None:
    if body.is_compliance and actor.role != UserRole.HR:
        raise InvalidRequestError("Only HR can make a step mandatory training.")


def _materials(
    session: Session, template: RaciTemplate, body: TemplateTaskIn, old: TemplateTask | None
) -> list[dict[str, object]]:
    """Checked links, and files with the name and size the server knows."""
    kept = {m["file_id"]: m for m in (old.materials if old else []) if "file_id" in m}
    found = []
    for item in body.materials:
        saved = item.model_dump(
            mode="json", include={"title", "given_by", "url", "file_id"}, exclude_none=True
        )
        if item.url is not None:
            saved["url"] = valid_link(item.url)
        if item.file_id is not None:
            file = session.get(TemplateFile, item.file_id)
            # A company step brings its file along from another plan.
            if file is None or (file.template_id != template.id and str(file.id) not in kept):
                raise InvalidRequestError("That file was not found. Please add it again.")
            saved |= {"file_name": file.file_name, "size_bytes": file.size_bytes}
        found.append(saved)
    return found


def _details(
    session: Session,
    template: RaciTemplate,
    body: TemplateTaskIn,
    old: TemplateTask | None = None,
) -> dict[str, object]:
    return body.model_dump() | {
        "materials": _materials(session, template, body, old),
        "phase": phase_of(body.due_day),
        "consulted": [p.value for p in body.consulted],
        "informed": [p.value for p in body.informed],
    }


def add_task(session: Session, actor: Actor, key: str, body: TemplateTaskIn) -> Saved:
    """New joiners get this step. Plans already running stay as they are."""
    task = _add(session, actor, editable_template(session, actor, key), body)
    return Saved(id=task.id, status="added")


def add_suggested(session: Session, actor: Actor, key: str, bodies: list[TemplateTaskIn]) -> Saved:
    """Every idea the person chose, or none of them if one cannot be added."""
    template = editable_template(session, actor, key)
    for body in bodies:
        _add(session, actor, template, body, suggested=True)
    return Saved(id=template.id, status="added")


def _add(
    session: Session,
    actor: Actor,
    template: RaciTemplate,
    body: TemplateTaskIn,
    *,
    suggested: bool = False,
) -> TemplateTask:
    _check_mandatory(actor, body)
    tasks = current_tasks(session, template)
    if len(tasks) >= MAX_STEPS:
        raise InvalidRequestError(f"A template can have up to {MAX_STEPS} steps.")
    if body.title.casefold() in {t.title.casefold() for t in tasks}:
        raise ConflictError(f"This template already has a step called “{body.title}”.")
    before = [t for t in tasks if t.due_day <= body.due_day]
    position = before[-1].position + 1 if before else 1
    # Older versions move too, so running plans keep their order.
    session.execute(
        update(TemplateTask)
        .where(TemplateTask.template_id == template.id, TemplateTask.position >= position)
        .values(position=TemplateTask.position + 1)
    )
    task = TemplateTask(
        **_details(session, template, body),
        template_id=template.id,
        key=f"{ROLE_STEP}{uuid.uuid4().hex[:12]}",
        position=position,
    )
    session.add(task)
    session.flush()
    after = {"title": task.title, "due_day": task.due_day, "suggested": suggested}
    audit.record(session, actor, "template_task", task.id, "add", after=after)
    return task


def _one_step(tasks: list[TemplateTask], task_id: uuid.UUID) -> TemplateTask:
    task = next((t for t in tasks if t.id == task_id), None)
    if task is None:
        raise NotFoundError("That step was changed or removed. Please refresh.")
    return task


def remove_task(session: Session, actor: Actor, key: str, task_id: uuid.UUID) -> Saved:
    """Only while the plan is a draft. The step is kept out of sight, as with any old version."""
    template = editable_template(session, actor, key)
    if template.status == TemplateStatus.PUBLISHED:
        raise ConflictError("This plan is in use, so its steps cannot be removed.")
    task = _one_step(current_tasks(session, template), task_id)
    if not _can_remove(actor, template, task):
        raise InvalidRequestError("Every joiner gets this step, so it cannot be removed here.")
    task.retired_at = datetime.now(UTC)
    audit.record(session, actor, "template_task", task.id, "remove", before={"title": task.title})
    return Saved(id=task.id, status="removed")


def edit_task(
    session: Session, actor: Actor, key: str, task_id: uuid.UUID, body: TemplateTaskIn
) -> Saved:
    """Save a new version for future joiners. Plans already running keep the old one."""
    template = editable_template(session, actor, key)
    tasks = current_tasks(session, template)
    old = _one_step(tasks, task_id)
    if not _can_change_step(actor, old):
        raise InvalidRequestError("Every joiner gets this step, so only HR can change it.")
    _check_mandatory(actor, body)
    if body.title.casefold() in {t.title.casefold() for t in tasks if t is not old}:
        raise ConflictError(f"This template already has a step called “{body.title}”.")
    if old.survey_checkpoint is not None:
        _keeps_check_in(old, body)
    details = _details(session, template, body, old)
    changed = [name for name, value in details.items() if getattr(old, name) != value]
    if not changed:
        raise InvalidRequestError("Nothing has been changed.")
    old.retired_at = datetime.now(UTC)
    session.flush()
    new = TemplateTask(
        **details,
        template_id=template.id,
        key=old.key,
        position=old.position,
        resource_id=old.resource_id,
        survey_checkpoint=old.survey_checkpoint,
    )
    session.add(new)
    session.flush()
    after = {"replaces": str(old.id), "changed": changed}
    audit.record(session, actor, "template_task", new.id, "edit", after=after)
    return Saved(id=new.id, status="saved")


def _keeps_check_in(old: TemplateTask, body: TemplateTaskIn) -> None:
    """The form opens on its own day and only the joiner can answer it."""
    if body.responsible != TaskParty.JOINER or body.requires_review or body.is_compliance:
        raise InvalidRequestError("A check-in belongs to the joiner and cannot need a review.")
    if body.materials:
        raise InvalidRequestError("A check-in opens in this app, so it needs no links or files.")
    if body.documents:
        raise InvalidRequestError("A check-in is a short form, so it cannot ask for documents.")
    if body.needs_session:
        raise InvalidRequestError("A check-in can be answered any time, so it needs no session.")
    if old.survey_checkpoint is not None and body.due_day < old.survey_checkpoint:
        raise InvalidRequestError(
            f"This check-in opens on day {old.survey_checkpoint}, so it cannot be due earlier."
        )
