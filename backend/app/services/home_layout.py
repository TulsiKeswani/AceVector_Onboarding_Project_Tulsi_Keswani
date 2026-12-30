"""Each HR person's own arrangement of the Home page."""

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import ForbiddenError
from app.models import User
from app.schemas.common import Saved
from app.schemas.home_layout import HomeLayout


def saved_layout(session: Session, actor: Actor) -> HomeLayout | None:
    # Everyone shares the sample account, so nobody's choice may change it for the others.
    if not actor.with_password:
        return None
    stored = session.get_one(User, actor.id).home_layout
    try:
        return HomeLayout.model_validate(stored) if stored else None
    except ValidationError:  # Saved before a card was renamed or removed.
        return None


def save_layout(session: Session, actor: Actor, layout: HomeLayout | None) -> Saved:
    """Nothing is audited, because it changes only how this person's own page looks."""
    if not actor.with_password:
        raise ForbiddenError("The sample account keeps its layout only in your browser.")
    session.get_one(User, actor.id).home_layout = layout.model_dump(mode="json") if layout else None
    session.flush()
    return Saved(id=actor.id, status="saved" if layout else "reset")
