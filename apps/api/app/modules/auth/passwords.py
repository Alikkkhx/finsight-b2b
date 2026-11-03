"""Bounded Argon2id primitives. No logging, persistence or implicit password changes."""

import re

from argon2 import PasswordHasher, Type
from argon2.exceptions import HashingError, InvalidHashError, VerificationError

MIN_PASSWORD_LENGTH = 15
MAX_PASSWORD_LENGTH = 128

# Explicit profile: 64 MiB, three iterations, four lanes, 16-byte salt, 32-byte hash.
# Keep this in sync with the frozen DB envelope constraint via a NEW migration.
_HASHER = PasswordHasher(
    time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16, type=Type.ID
)
_HASH_ENVELOPE = re.compile(
    r"\A\$argon2id\$v=19\$m=65536,t=3,p=4\$[A-Za-z0-9+/]{22}\$[A-Za-z0-9+/]{43}\Z"
)


def _valid_password(password: object) -> bool:
    if (
        not isinstance(password, str)
        or not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH
    ):
        return False
    try:
        password.encode("utf-8", errors="strict")
    except UnicodeError:
        return False
    return True


def hash_password(password: str) -> str:
    """Hash the exact supplied Unicode text; do not strip, normalize or truncate it."""
    if not _valid_password(password):
        raise ValueError("Password must contain 15 to 128 valid Unicode characters")
    try:
        return _HASHER.hash(password)
    except HashingError:
        raise RuntimeError("Password hashing is unavailable") from None


def verify_password(password: str, encoded_hash: str) -> bool:
    """Reject unsupported PHC profiles before the library allocates Argon2 memory.

    Only this project's current profile is supported; legacy/rehash support must be
    introduced deliberately. This primitive is not an HTTP authentication endpoint
    and does not claim timing equivalence for invalid users or malformed hashes.
    """
    if not _valid_password(password):
        return False
    if (
        not isinstance(encoded_hash, str)
        or len(encoded_hash) != 97
        or _HASH_ENVELOPE.fullmatch(encoded_hash) is None
    ):
        return False
    try:
        return _HASHER.verify(encoded_hash, password)
    except InvalidHashError, VerificationError, ValueError:
        return False
