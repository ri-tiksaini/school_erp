"""Safe text normalization without fragile SQL-keyword blocking."""

from __future__ import annotations

import unicodedata


def sanitize_text(value: str, *, max_length: int | None = None) -> str:
    """Normalize Unicode and strip non-printable control characters safely."""
    normalized = unicodedata.normalize("NFC", value)
    cleaned = "".join(
        ch for ch in normalized if ch in ("\n", "\t") or unicodedata.category(ch)[0] != "C"
    ).strip()
    if max_length is not None and len(cleaned) > max_length:
        return cleaned[:max_length]
    return cleaned
