"""SHA-256 streaming checksums and tamper detection for backups and exports."""

from __future__ import annotations

import hashlib
import hmac
from pathlib import Path


def sha256_file(path: Path) -> str:
    """Compute hex SHA-256 digest of a file in 64KB chunks."""
    hasher = hashlib.sha256()
    with Path(path).open("rb") as handle:
        while chunk := handle.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def verify_sha256(path: Path, expected_hex: str) -> bool:
    """Constant-time checksum verification detecting accidental corruption or tampering."""
    actual = sha256_file(path)
    return hmac.compare_digest(actual.lower(), expected_hex.strip().lower())
