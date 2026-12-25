"""The fixed plan for each role. HR may change what future joiners get, never a running plan."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload

from app.core.access import Actor
from app.core.errors import ConflictError, InvalidRequestError, NotFoundError
from app.models import OnboardingAssignment, RaciTemplate, TemplateTask
from app.models.enums import AssignmentStatus, Phase, TaskParty
from app.schemas.common import Saved
from app.schemas.hr import TemplateOut, TemplateSummaryOut, TemplateTaskIn, TemplateTaskOut
from app.services import audit

MAX_STEPS = 60


def phase_of(due_day: int) -> Phase:
    if due_day < 1:
        return Phase.PRE_JOINING
    return Phase.ONBOARDING if due_day <= 30 else Phase.POST_ONBOARDING


def list_templates(session: Session) -> list[TemplateSummaryOut]:
    counts = session.execute(
        select(TemplateTask.template_id, func.count())
        .where(TemplateTask.retired_at.is_(None))
        .group_by(TemplateTask.template_id)
    )
    steps = {template_id: count for template_id, count in counts}
    joiners = _joiners(session)
    return [
        TemplateSummaryOut(
            key=t.key,
            designation=t.designation,
            steps=steps.get(t.id, 0),
            joiners=joiners.get(t.id, 0),
        )
        for t in session.scalars(select(RaciTemplate).order_by(RaciTemplate.designation))
    ]


def _joiners(session: Session) -> dict[uuid.UUID, int]:
    query = (
        select(OnboardingAssignment.template_id, func.count())
        .where(OnboardingAssignment.status == AssignmentStatus.ACTIVE)
        .group_by(OnboardingAssignment.template_id)
    )
    return {template_id: count for template_id, count in session.execute(query)}


def _find(session: Session, key: str, *, lock: bool = False) -> RaciTemplate:
    query = select(RaciTemplate).where(RaciTemplate.key == key)
    template = session.scalar(query.with_for_update() if lock else query)
    if template is None:
        raise NotFoundError("That template was not found.")
    return template


def _task_out(task: TemplateTask) -> TemplateTaskOut:
    return TemplateTaskOut(
        id=task.id,
        title=task.title,
        summary=task.summary,
        phase=task.phase,
        due_day=task.due_day,
        responsible=task.responsible,
        accountable=task.accountable,
        consulted=[TaskParty(p) for p in task.consulted],
        informed=[TaskParty(p) for p in task.informed],
        requires_review=task.requires_review,
        is_compliance=task.is_compliance,
        needs_link=task.is_dynamic_slot,
        survey_checkpoint=task.survey_checkpoint,
        guide=task.resource.title if task.resource else None,
    )


def _current(session: Session, template: RaciTemplate) -> list[TemplateTask]:
    query = (
        select(TemplateTask)
        .where(TemplateTask.template_id == template.id, TemplateTask.retired_at.is_(None))
        .options(joinedload(TemplateTask.resource))
        .order_by(TemplateTask.position, TemplateTask.due_day)
    )
    return list(session.scalars(query))


def get_template(session: Session, key: str) -> TemplateOut:
    template = _find(session, key)
    tasks = _current(session, template)
    return TemplateOut(
        key=template.key,
        designation=template.designation,
        steps=len(tasks),
        joiners=_joiners(session).get(template.id, 0),
        tasks=[_task_out(t) for t in tasks],
    )


def _details(body: TemplateTaskIn) -> dict[str, object]:
    return body.model_dump() | {
        "phase": phase_of(body.due_day),
        "consulted": [p.value for p in body.consulted],
        "informed": [p.value for p in body.informed],
    }


def add_task(session: Session, actor: Actor, key: str, body: TemplateTaskIn) -> Saved:
    """New joiners get this step. Plans already running stay as they are."""
    template = _find(session, key, lock=True)
    tasks = _current(session, template)
    if len(tasks) >= MAX_STEPS:
        raise InvalidRequestError(f"A template can have up to {MAX_STEPS} steps.")
    if body.title.casefold() in {t.title.casefold() for t in tasks}:
        raise ConflictError("This template already has a step with that title.")
    before = [t for t in tasks if t.due_day <= body.due_day]
    position = before[-1].position + 1 if before else 1
    # Older versions move too, so running plans keep their order.
    session.execute(
        update(TemplateTask)
        .where(TemplateTask.template_id == template.id, TemplateTask.position >= position)
        .values(position=TemplateTask.position + 1)
    )
    task = TemplateTask(
        **_details(body),
        template_id=template.id,
        key=f"custom_{uuid.uuid4().hex[:12]}",
        position=position,
    )
    session.add(task)
    session.flush()
    after = {"title": task.title, "due_day": task.due_day}
    audit.record(session, actor, "template_task", task.id, "add", after=after)
    return Saved(id=task.id, status="added")


def edit_task(
    session: Session, actor: Actor, key: str, task_id: uuid.UUID, body: TemplateTaskIn
) -> Saved:
    """Save a new version for future joiners. Plans already running keep the old one."""
    template = _find(session, key, lock=True)
    tasks = _current(session, template)
    old = next((t for t in tasks if t.id == task_id), None)
    if old is None:
        raise NotFoundError("That step was changed or removed. Please refresh.")
    if body.title.casefold() in {t.title.casefold() for t in tasks if t is not old}:
        raise ConflictError("This template already has a step with that title.")
    if old.survey_checkpoint is not None:
        _keeps_check_in(old, body)
    details = _details(body)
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
        is_dynamic_slot=old.is_dynamic_slot,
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
    if old.survey_checkpoint is not None and body.due_day < old.survey_checkpoint:
        raise InvalidRequestError(
            f"This check-in opens on day {old.survey_checkpoint}, so it cannot be due earlier."
        )
