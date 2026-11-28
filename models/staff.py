"""Staff dataclasses for directory and profile screens."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Staff:
    """School employee record with role-masked bank details."""

    id: int
    employee_code: str
    full_name: str
    department: str
    designation: str = ""
    phone: str = ""
    email: str = ""
    joining_date: str = ""
    photo_rel_path: str | None = None
    bank_details: str | None = None
    is_active: bool = True
    created_at: str = ""
    updated_at: str = ""


@dataclass(frozen=True, slots=True)
class StaffCreate:
    """Input payload for adding a new staff member."""

    full_name: str
    department: str = "General"
    designation: str = ""
    phone: str = ""
    email: str = ""
    joining_date: str | None = None
    bank_details: str | None = None
    photo_source_path: str | None = None
