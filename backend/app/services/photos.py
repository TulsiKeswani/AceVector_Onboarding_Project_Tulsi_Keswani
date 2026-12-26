"""A small photo of a joiner, so HR can recognise people. HR adds and removes it."""

import base64
import binascii
import uuid

from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.errors import ConflictError, InvalidRequestError, NotFoundError
from app.models import Photo, User
from app.schemas.common import Saved
from app.services import audit
from app.services.organisation import one_joiner

MAX_PHOTO_BYTES = 32 * 1024


def _kind(content: bytes) -> str | None:
    """From the file itself, as a name or a stated type can be wrong."""
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


def get_photo(session: Session, photo_id: uuid.UUID) -> Photo:
    photo = session.get(Photo, photo_id)
    if photo is None:
        raise NotFoundError("That photo was not found.")
    return photo


def _forget(session: Session, person: User) -> None:
    """The old photo is deleted, not kept: nobody needs it once it is replaced."""
    old = session.get(Photo, person.photo_id) if person.photo_id else None
    person.photo_id = None
    session.flush()
    if old is not None:
        session.delete(old)


def set_photo(session: Session, actor: Actor, assignment_id: uuid.UUID, image: str) -> Saved:
    person = one_joiner(session, actor, assignment_id).employee
    try:
        content = base64.b64decode(image, validate=True)
    except (binascii.Error, ValueError):
        raise InvalidRequestError("That photo could not be read.") from None
    kind = _kind(content)
    if kind is None or len(content) > MAX_PHOTO_BYTES:
        raise InvalidRequestError("Choose a JPG, PNG or WebP photo.")
    _forget(session, person)
    photo = Photo(content=content, kind=kind)
    session.add(photo)
    session.flush()
    person.photo_id = photo.id
    audit.record(session, actor, "assignment", assignment_id, "add_photo")
    return Saved(id=photo.id, status="photo_added")


def remove_photo(session: Session, actor: Actor, assignment_id: uuid.UUID) -> Saved:
    person = one_joiner(session, actor, assignment_id).employee
    if person.photo_id is None:
        raise ConflictError("There is no photo to remove.")
    _forget(session, person)
    audit.record(session, actor, "assignment", assignment_id, "remove_photo")
    return Saved(id=assignment_id, status="photo_removed")
