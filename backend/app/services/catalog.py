"""Loads templates and resources from data/onboarding_catalog.json."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import RaciTemplate, Resource, TemplateTask
from app.models.enums import Phase, ResourceKind, TaskParty

CATALOG_FILE = Path(__file__).resolve().parents[1] / "data" / "onboarding_catalog.json"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ResourceSpec(_Strict):
    key: str
    title: str
    kind: ResourceKind
    content: str


class MaterialSpec(_Strict):
    title: str
    given_by: Literal["manager", "hr"]


class TaskSpec(_Strict):
    key: str
    title: str
    summary: str
    phase: Phase
    responsible: TaskParty
    accountable: TaskParty
    due_day: int
    requires_review: bool = False
    is_compliance: bool = False
    # Named here with who gives it. Nothing is the same for everyone, so no file or link.
    materials: list[MaterialSpec] = []
    needs_session: bool = False
    survey_checkpoint: int | None = None
    resource: str | None = None
    documents: list[str] = []


class TaskOverride(_Strict):
    """What a designation may change: wording and material, not owners or timing."""

    title: str
    summary: str
    resource: str | None = None


class TemplateSpec(_Strict):
    key: str
    designation: str
    overrides: dict[str, TaskOverride]
    resource: ResourceSpec


class Catalog(_Strict):
    shared_tasks: list[TaskSpec]
    shared_resources: list[ResourceSpec]
    templates: list[TemplateSpec]


def default_advice(responsible: TaskParty, accountable: TaskParty) -> dict[str, list[str]]:
    """The C and I of a shared step. HR can change them for each template."""
    if responsible != TaskParty.JOINER:
        return {"consulted": [], "informed": [TaskParty.JOINER.value]}
    if accountable == TaskParty.HR:
        return {"consulted": [], "informed": [TaskParty.MANAGER.value]}
    return {"consulted": [TaskParty.BUDDY.value], "informed": [TaskParty.HR.value]}


def load_catalog(path: Path = CATALOG_FILE) -> Catalog:
    return Catalog.model_validate_json(path.read_text(encoding="utf-8"))


def tasks_for(template: TemplateSpec, shared: list[TaskSpec]) -> list[TaskSpec]:
    unknown = template.overrides.keys() - {t.key for t in shared}
    if unknown:
        raise ValueError(f"{template.key} overrides unknown tasks: {sorted(unknown)}")
    tasks = [
        t.model_copy(update=template.overrides[t.key].model_dump(exclude_none=True))
        if t.key in template.overrides
        else t
        for t in shared
    ]
    untitled = [t.key for t in tasks if not t.title or not t.summary]
    if untitled:
        raise ValueError(f"{template.key} has tasks without wording: {untitled}")
    return tasks


def sync_catalog(session: Session, catalog: Catalog) -> None:
    """Add anything missing. Existing templates are never changed, as joiners rely on them."""
    templates = {t.key: t for t in session.scalars(select(RaciTemplate))}
    resources = {r.key: r for r in session.scalars(select(Resource))}
    new_specs = [spec for spec in catalog.templates if spec.key not in templates]

    for spec in new_specs:
        templates[spec.key] = RaciTemplate(key=spec.key, designation=spec.designation)
        session.add(templates[spec.key])
    session.flush()

    wanted = [(r, None) for r in catalog.shared_resources] + [
        (t.resource, templates[t.key].id) for t in catalog.templates
    ]
    for item, template_id in wanted:
        if item.key not in resources:
            resources[item.key] = Resource(**item.model_dump(), template_id=template_id)
            session.add(resources[item.key])
    session.flush()

    for spec in new_specs:
        for position, task in enumerate(tasks_for(spec, catalog.shared_tasks), start=1):
            session.add(
                TemplateTask(
                    **task.model_dump(exclude={"resource"}),
                    **default_advice(task.responsible, task.accountable),
                    template_id=templates[spec.key].id,
                    resource_id=resources[task.resource].id if task.resource else None,
                    position=position,
                )
            )
    session.flush()
    session.expire_all()
