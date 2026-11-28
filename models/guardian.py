"""Guardian dataclasses and student-guardian link records."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Guardian:
    """Represents a parent or legal guardian linked to one or more students."""

    id: int
    full_name: str
    phone: str = ""
    email: str = ""
    occupation: str = ""
    address: str = ""
    relationship: str = "Parent"
    is_primary: bool = False


@dataclass(frozen=True, slots=True)
class GuardianCreate:
    """Input payload for creating and linking a guardian to a student."""

    full_name: str
    phone: str = ""
    email: str = ""
    occupation: str = ""
    address: str = ""
    relationship: str = "Parent"
    is_primary: bool = True
