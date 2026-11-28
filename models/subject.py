"""Subject domain model."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Subject:
    """Academic subject assigned to classes and exams."""

    id: int
    code: str
    name: str
    is_elective: bool = False
    max_marks: int = 100
