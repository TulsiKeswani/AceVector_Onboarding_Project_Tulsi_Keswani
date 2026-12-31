import hashlib
from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import Cookie, Depends, Header, Query, Request
from pydantic import BaseModel
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.core.access import Actor
from app.core.database import session_factory
from app.core.errors import ConflictError, UnauthenticatedError
from app.core.security import SignIn, read_token
from app.core.settings import Settings, get_settings
from app.models import EndedSession, IdempotencyKey, User
from app.schemas.common import Saved

SESSION_COOKIE = "acevector_session"


def get_session() -> Iterator[Session]:
    """Reads never commit. Changes commit inside Mutation.run."""
    with session_factory()() as session:
        yield session


DbSession = Annotated[Session, Depends(get_session)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def get_sign_in(
    settings: AppSettings,
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> SignIn:
    if token is None:
        raise UnauthenticatedError("Please sign in.")
    return read_token(token, settings)


CurrentSignIn = Annotated[SignIn, Depends(get_sign_in)]


def get_current_user(session: DbSession, sign_in: CurrentSignIn) -> User:
    ended = exists().where(EndedSession.id == sign_in.session_id)
    user = session.scalar(select(User).where(User.id == sign_in.user_id, User.is_active, ~ended))
    if user is None or (
        # A token keeps whole seconds only.
        user.password_set_at is not None
        and sign_in.started_at < user.password_set_at.replace(microsecond=0)
    ):
        raise UnauthenticatedError("Please sign in again.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_actor(user: CurrentUser, sign_in: CurrentSignIn) -> Actor:
    return Actor.from_user(user, with_password=sign_in.with_password)


CurrentActor = Annotated[Actor, Depends(get_actor)]


class Mutation:
    """Runs a change once per Idempotency-Key and commits it with its stored response."""

    def __init__(
        self,
        request: Request,
        session: DbSession,
        actor: CurrentActor,
        idempotency_key: Annotated[str, Header(min_length=8, max_length=128)],
    ) -> None:
        self.request = request
        self.session = session
        self.actor = actor
        self.key = idempotency_key

    def run(self, payload: BaseModel | None, change: Callable[[], Saved]) -> Saved:
        body = payload.model_dump_json() if payload else ""
        fingerprint = f"{self.request.method} {self.request.url.path} {body}"
        request_hash = hashlib.sha256(fingerprint.encode()).hexdigest()

        # Repeats of the same key wait here until the first one has finished.
        lock = func.hashtextextended(f"{self.actor.id}:{self.key}", 0)
        self.session.execute(select(func.pg_advisory_xact_lock(lock)))
        stored = self.session.scalar(
            select(IdempotencyKey).where(
                IdempotencyKey.actor_id == self.actor.id, IdempotencyKey.key == self.key
            )
        )
        if stored is not None:
            if stored.request_hash != request_hash:
                raise ConflictError("This request was already used for something else.")
            return Saved.model_validate(stored.response)

        result = change()
        self.session.add(
            IdempotencyKey(
                actor_id=self.actor.id,
                key=self.key,
                request_hash=request_hash,
                status_code=200,
                response=result.model_dump(mode="json"),
            )
        )
        self.session.commit()
        return result


Change = Annotated[Mutation, Depends()]
