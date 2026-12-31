import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.errors import UnauthenticatedError
from app.core.settings import Settings

ALGORITHM = "HS256"
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


@lru_cache
def _decoy_hash() -> str:
    return _hasher.hash(uuid.uuid4().hex)


def verify_password(password: str, stored_hash: str | None) -> bool:
    """Takes the same time for unknown accounts, so sign-in does not reveal who exists."""
    try:
        matches = _hasher.verify(stored_hash or _decoy_hash(), password)
    except (VerificationError, InvalidHashError):
        return False
    return matches and stored_hash is not None


@dataclass(frozen=True)
class SignIn:
    user_id: uuid.UUID
    # False for a sample account, which anyone can open.
    with_password: bool
    # Tells this sign-in apart from others, so that signing out ends exactly this one.
    session_id: uuid.UUID
    started_at: datetime
    expires_at: datetime


def create_token(user_id: uuid.UUID, settings: Settings, *, with_password: bool = False) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(hours=settings.session_hours),
        "pwd": with_password,
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), ALGORITHM)


def read_token(token: str, settings: Settings) -> SignIn:
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["sub", "exp", "iat", "jti"]},
        )
        return SignIn(
            uuid.UUID(claims["sub"]),
            with_password=claims.get("pwd") is True,
            session_id=uuid.UUID(claims["jti"]),
            started_at=datetime.fromtimestamp(claims["iat"], UTC),
            expires_at=datetime.fromtimestamp(claims["exp"], UTC),
        )
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise UnauthenticatedError("Please sign in again.") from exc
