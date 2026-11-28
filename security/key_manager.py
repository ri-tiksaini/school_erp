"""Master key management backed by OS keyring or passphrase derivation (never a raw file in data/)."""

from __future__ import annotations

import base64
import hashlib
import logging
import secrets

_logger = logging.getLogger(__name__)
_SERVICE_NAME = "school_erp_master_key"
_ACCOUNT_NAME = "default_school"


class KeyManager:
    """Provides the 32-byte AES-256 master key without storing bare keys next to school.db."""

    def __init__(self, *, master_key: bytes | None = None, service_name: str = _SERVICE_NAME) -> None:
        self._service_name = service_name
        self._cached_key: bytes | None = master_key

    def get_master_key(self) -> bytes:
        """Retrieve or initialize the 32-byte master key from OS keyring (or session memory)."""
        if self._cached_key is not None:
            return self._cached_key

        try:
            import keyring

            stored = keyring.get_password(self._service_name, _ACCOUNT_NAME)
            if stored:
                key = base64.b64decode(stored.encode("ascii"))
                if len(key) == 32:
                    self._cached_key = key
                    return key

            new_key = secrets.token_bytes(32)
            keyring.set_password(
                self._service_name,
                _ACCOUNT_NAME,
                base64.b64encode(new_key).decode("ascii"),
            )
            self._cached_key = new_key
            return new_key
        except Exception as exc:
            _logger.warning(
                "OS keyring unavailable (%s); using ephemeral session key until unlocked.", exc
            )
            self._cached_key = secrets.token_bytes(32)
            return self._cached_key

    @staticmethod
    def derive_key_from_passphrase(passphrase: str, salt: bytes) -> bytes:
        """Derive a 32-byte key from an admin recovery passphrase using scrypt."""
        return hashlib.scrypt(
            passphrase.encode("utf-8"),
            salt=salt,
            n=2**14,
            r=8,
            p=1,
            dklen=32,
        )

    @staticmethod
    def format_recovery_key(key: bytes) -> str:
        """Format a 32-byte key as a printable base32 recovery code for offline backup storage."""
        encoded = base64.b32encode(key).decode("ascii").rstrip("=")
        return "-".join(encoded[i : i + 4] for i in range(0, len(encoded), 4))
