"""Encrypted attachment storage helper keeping photos and scans under data/files/."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import uuid

EncryptFn = Callable[[bytes], bytes]
DecryptFn = Callable[[bytes], bytes]


class FileStore:
    """Persists binary files encrypted-at-rest under data/files/<category>/."""

    def __init__(
        self,
        files_dir: Path,
        *,
        encrypt_fn: EncryptFn,
        decrypt_fn: DecryptFn,
    ) -> None:
        self._files_dir = Path(files_dir)
        self._encrypt_fn = encrypt_fn
        self._decrypt_fn = decrypt_fn

    def save_file(self, source_path: Path, *, category: str = "photos") -> str:
        """Read a local file, encrypt its bytes, and return its relative storage path."""
        raw = Path(source_path).read_bytes()
        return self.save_bytes(raw, category=category)

    def save_bytes(self, data: bytes, *, category: str = "photos") -> str:
        """Encrypt raw bytes and write them to a unique file under data/files/<category>/."""
        target_dir = self._files_dir / category
        target_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{uuid.uuid4().hex}.enc"
        rel_path = f"{category}/{filename}"
        encrypted = self._encrypt_fn(data)
        (self._files_dir / rel_path).write_bytes(encrypted)
        return rel_path

    def read_bytes(self, rel_path: str) -> bytes:
        """Decrypt and return the original bytes of a stored file in memory."""
        full_path = self._files_dir / rel_path
        if not full_path.exists():
            raise FileNotFoundError(f"Stored file not found: {rel_path}")
        return self._decrypt_fn(full_path.read_bytes())
