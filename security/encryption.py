"""AES-256-GCM encryption for stored attachments and sensitive database columns."""

from __future__ import annotations

import base64
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_PREFIX = "enc:v1:"
_NONCE_SIZE = 12


def _validate_key(key: bytes) -> None:
    if not isinstance(key, bytes) or len(key) != 32:
        raise ValueError("AES-256-GCM requires a 32-byte key.")


def encrypt_bytes(data: bytes, key: bytes) -> bytes:
    """Encrypt raw bytes with a fresh 96-bit nonce prepended to the ciphertext."""
    _validate_key(key)
    nonce = secrets.token_bytes(_NONCE_SIZE)
    ct = AESGCM(key).encrypt(nonce, data, None)
    return nonce + ct


def decrypt_bytes(blob: bytes, key: bytes) -> bytes:
    """Decrypt a nonce-prefixed AES-256-GCM ciphertext blob."""
    _validate_key(key)
    if len(blob) <= _NONCE_SIZE:
        raise ValueError("Encrypted payload is truncated or invalid.")
    nonce = blob[:_NONCE_SIZE]
    ct = blob[_NONCE_SIZE:]
    return AESGCM(key).decrypt(nonce, ct, None)


def encrypt_field(plaintext: str | None, key: bytes) -> str | None:
    """Encrypt an optional text column (e.g. medical notes, bank details) into ASCII."""
    if plaintext is None or plaintext == "":
        return None
    blob = encrypt_bytes(plaintext.encode("utf-8"), key)
    return _PREFIX + base64.b64encode(blob).decode("ascii")


def decrypt_field(ciphertext: str | None, key: bytes) -> str | None:
    """Decrypt an AES-256-GCM column string back into UTF-8 plaintext."""
    if not ciphertext:
        return None
    if not ciphertext.startswith(_PREFIX):
        return ciphertext
    raw = base64.b64decode(ciphertext[len(_PREFIX) :].encode("ascii"))
    return decrypt_bytes(raw, key).decode("utf-8")
