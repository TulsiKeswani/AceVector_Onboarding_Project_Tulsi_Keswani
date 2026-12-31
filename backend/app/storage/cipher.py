"""Locks files before they leave the app, so the storage service only ever holds scrambled data."""

import hashlib
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# Files from before locking was switched on do not start with this, and still open.
MARK = b"\x00ACE1\x00"
_NONCE = 12


class CannotUnlock(Exception):
    """The key is missing or is not the one the file was locked with, or the file was changed."""


def _box(secret: str) -> AESGCM:
    return AESGCM(hashlib.sha256(secret.encode()).digest())


def lock(content: bytes, secret: str, name: str) -> bytes:
    """AES-256-GCM. `name` ties the file to its place, so two files cannot be swapped."""
    nonce = os.urandom(_NONCE)
    return MARK + nonce + _box(secret).encrypt(nonce, content, name.encode())


def unlock(content: bytes, secret: str | None, name: str) -> bytes:
    if not content.startswith(MARK):
        return content
    if secret is None:
        raise CannotUnlock
    start = len(MARK) + _NONCE
    try:
        return _box(secret).decrypt(content[len(MARK) : start], content[start:], name.encode())
    except (InvalidTag, ValueError) as exc:
        raise CannotUnlock from exc
