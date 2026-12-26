"""Suggests which hiring manager to ask for a new role's plan. HR always makes the choice.

Fixed rules, so the reason is always clear: someone who already said no comes last, then the role's
own department, the fewest plans still to write, experience of a similar role and the fewest new
joiners. How well a manager's team is doing is never used."""

import re
import uuid
from collections import Counter, defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.access import Actor
from app.core.errors import ForbiddenError
from app.models import OnboardingAssignment, RaciTemplate, TemplateDecline, User
from app.models.enums import AssignmentStatus, TemplateStatus, UserRole
from app.schemas.hr import PlanWriterOut

# Words that say how senior someone is, not what they do.
_RANK = {"and", "associate", "head", "junior", "lead", "manager", "of", "senior", "the"}


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower())) - _RANK


def suggest_writers(
    session: Session,
    actor: Actor,
    department_id: uuid.UUID,
    role: str,
    template_key: str | None = None,
) -> list[PlanWriterOut]:
    """Every active manager, the most suitable first. Whoever has the draft now is left out."""
    if actor.role != UserRole.HR:
        raise ForbiddenError("This is for the HR team.")
    template = session.scalar(select(RaciTemplate).where(RaciTemplate.key == template_key))
    holder = None
    declined: set[uuid.UUID] = set()
    if template is not None:
        if template.status == TemplateStatus.WITH_MANAGER:
            holder = template.manager_id
        declined = set(
            session.scalars(
                select(TemplateDecline.manager_id).where(TemplateDecline.template_id == template.id)
            )
        )

    to_write: Counter[uuid.UUID] = Counter()
    known: defaultdict[uuid.UUID, set[str]] = defaultdict(set)
    for manager_id, status, designation in session.execute(
        select(RaciTemplate.manager_id, RaciTemplate.status, RaciTemplate.designation).where(
            RaciTemplate.manager_id.is_not(None)
        )
    ):
        if manager_id is None:
            continue
        if status == TemplateStatus.WITH_MANAGER:
            to_write[manager_id] += 1
        else:
            known[manager_id].add(designation)

    joiners: Counter[uuid.UUID] = Counter()
    for manager_id, designation, count in session.execute(
        select(OnboardingAssignment.manager_id, RaciTemplate.designation, func.count())
        .join(RaciTemplate, RaciTemplate.id == OnboardingAssignment.template_id)
        .where(OnboardingAssignment.status == AssignmentStatus.ACTIVE)
        .group_by(OnboardingAssignment.manager_id, RaciTemplate.designation)
    ):
        joiners[manager_id] += count
        known[manager_id].add(designation)

    wanted = _words(role)
    managers = session.scalars(
        select(User)
        .where(User.role == UserRole.MANAGER, User.is_active)
        .options(joinedload(User.department))
    )
    found = [
        PlanWriterOut(
            id=m.id,
            name=m.full_name,
            department_name=m.department.name,
            in_department=m.department_id == department_id,
            plans_to_write=to_write[m.id],
            joiners=joiners[m.id],
            similar_role=next((d for d in sorted(known[m.id]) if wanted & _words(d)), None),
            declined=m.id in declined,
        )
        for m in managers
        if m.id != holder
    ]
    return sorted(
        found,
        key=lambda w: (
            w.declined,
            not w.in_department,
            w.plans_to_write,
            w.similar_role is None,
            w.joiners,
            w.name,
        ),
    )
