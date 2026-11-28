"""Academic year domain models."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AcademicYear:
    """Represents one school session (e.g. 2026-27)."""

    id: int
    name: str
    start_date: str
    end_date: str
    is_current: bool = False
