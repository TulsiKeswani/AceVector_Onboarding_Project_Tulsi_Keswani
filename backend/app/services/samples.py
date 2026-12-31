"""Sample accounts and form details, so a first-time visitor can try every role.

Used only when DEMO_SIGN_IN is on. Only the people listed in the data file can be signed in.
"""

import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models import User
from app.schemas.auth import SampleOut
from app.schemas.hr import OptionsOut, SampleJoinerOut

SAMPLES_FILE = Path(__file__).resolve().parents[1] / "data" / "samples.json"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SignInSpec(_Strict):
    key: str
    email: str
    title: str
    about: str


class JoinerSpec(_Strict):
    names: list[str]
    department: str
    template_key: str


class Samples(_Strict):
    sign_ins: list[SignInSpec]
    joiner: JoinerSpec


@lru_cache
def load_samples() -> Samples:
    return Samples.model_validate_json(SAMPLES_FILE.read_text(encoding="utf-8"))


def _people(session: Session) -> dict[str, User]:
    emails = [s.email for s in load_samples().sign_ins]
    query = select(User).where(User.email.in_(emails), User.is_active)
    return {user.email: user for user in session.scalars(query)}


def is_sample(email: str) -> bool:
    """Whether visitors use this person to try the platform."""
    return any(email == s.email for s in load_samples().sign_ins)


def list_samples(session: Session) -> list[SampleOut]:
    people = _people(session)
    return [
        SampleOut(key=s.key, title=s.title, about=s.about, full_name=people[s.email].full_name)
        for s in load_samples().sign_ins
        if s.email in people
    ]


def sample_user(session: Session, key: str) -> User:
    people = _people(session)
    for spec in load_samples().sign_ins:
        if spec.key == key and spec.email in people:
            return people[spec.email]
    raise NotFoundError("That sample account is not available.")


def sample_joiner(options: OptionsOut) -> SampleJoinerOut | None:
    """Made-up details for the new joiner form. The address is new each time."""
    spec = load_samples().joiner
    department = next((d for d in options.departments if d.name == spec.department), None)
    manager = next(
        (m for m in options.managers if department and m.department_id == department.id), None
    )
    if department is None or manager is None:
        return None
    name = secrets.choice(spec.names)
    return SampleJoinerOut(
        full_name=name,
        email=f"{name.lower().replace(' ', '.')}.{secrets.token_hex(3)}@example.com",
        department_id=department.id,
        template_key=spec.template_key,
        manager_id=manager.id,
    )
