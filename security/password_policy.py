"""Argon2id password hashing and policy enforcement."""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import secrets

from core.result import PolicyResult

_logger = logging.getLogger(__name__)

MIN_PASSWORD_LENGTH = 10

_COMMON_PASSWORDS: frozenset[str] = frozenset(
    {
        "1234567890",
        "12345678901",
        "password123",
        "password1234",
        "qwerty12345",
        "admin12345",
        "admin@1234",
        "school1234",
        "welcome123",
        "letmein123",
        "iloveyou123",
        "changeme123",
        "default123",
    }
)

try:
    from argon2 import PasswordHasher as _Argon2Hasher
    from argon2 import Type as _Argon2Type
    from argon2.exceptions import InvalidHashError, VerifyMismatchError

    _ARGON2 = _Argon2Hasher(
        time_cost=3,
        memory_cost=65536,
        parallelism=2,
        hash_len=32,
        salt_len=16,
        type=_Argon2Type.ID,
    )
    HASH_BACKEND = "argon2id"
except ImportError:  # Fallback for environments without argon2-cffi installed
    _ARGON2 = None
    InvalidHashError = ValueError  # type: ignore[assignment,misc]
    VerifyMismatchError = ValueError  # type: ignore[assignment,misc]
    HASH_BACKEND = "scrypt-fallback"


def check_policy(password: str, *, username: str | None = None) -> PolicyResult:
    """Enforce minimum password strength without leaking credentials in logs."""
    errors: list[str] = []
    if len(password) < MIN_PASSWORD_LENGTH:
        errors.append(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.")

    lowered = password.lower()
    if username and len(username.strip()) >= 3 and username.strip().lower() in lowered:
        errors.append("Password must not contain the username.")

    if lowered in _COMMON_PASSWORDS:
        errors.append("Password is too common; choose a stronger passphrase.")

    has_letter = any(ch.isalpha() for ch in password)
    has_digit = any(ch.isdigit() for ch in password)
    if not (has_letter and has_digit):
        errors.append("Password must contain at least one letter and one number.")

    return PolicyResult(ok=not errors, errors=tuple(errors))


def hash_password(password: str) -> str:
    """Hash a plaintext password with Argon2id (or scrypt fallback if unavailable)."""
    if _ARGON2 is not None:
        return _ARGON2.hash(password)

    _logger.warning("argon2-cffi not installed; using stdlib scrypt fallback.")
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${base64.b64encode(salt).decode('ascii')}${base64.b64encode(dk).decode('ascii')}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id or scrypt hash."""
    if stored_hash.startswith("$argon2"):
        if _ARGON2 is None:
            raise RuntimeError("argon2-cffi is required to verify Argon2id password hashes.")
        try:
            return bool(_ARGON2.verify(stored_hash, password))
        except (VerifyMismatchError, InvalidHashError):
            return False

    if stored_hash.startswith("scrypt$"):
        parts = stored_hash.split("$")
        if len(parts) != 3:
            return False
        salt = base64.b64decode(parts[1].encode("ascii"))
        expected = base64.b64decode(parts[2].encode("ascii"))
        actual = hashlib.scrypt(
            password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=len(expected)
        )
        return hmac.compare_digest(actual, expected)

    return False
