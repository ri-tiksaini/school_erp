"""Search result DTO returned by SearchService and rendered in QuickLookupDialog."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SearchHit:
    """Single ranked hit from FTS5 quick lookup, barcode scan, or recent history."""

    entity_type: str  # "student", "staff", etc.
    entity_id: int
    identifier: str
    title: str
    subtitle: str = ""
    section_id: int | None = None
    rank: float = 0.0
