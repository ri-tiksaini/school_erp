"""Student dataclasses for list rows, forms, and full profile views."""

from __future__ import annotations

from dataclasses import dataclass, field

from models.guardian import Guardian


@dataclass(frozen=True, slots=True)
class Student:
    """Core student record returned by repositories and services."""

    id: int
    admission_no: str
    first_name: str
    last_name: str
    full_name: str
    dob: str | None = None
    gender: str = ""
    blood_group: str = ""
    phone: str = ""
    email: str = ""
    address: str = ""
    photo_rel_path: str | None = None
    status: str = "ACTIVE"
    admission_date: str = ""
    medical_notes: str | None = None
    created_at: str = ""
    updated_at: str = ""


@dataclass(frozen=True, slots=True)
class StudentCreate:
    """Validated input payload for admitting a new student."""

    first_name: str
    last_name: str = ""
    dob: str | None = None
    gender: str = ""
    blood_group: str = ""
    phone: str = ""
    email: str = ""
    address: str = ""
    admission_date: str | None = None
    medical_notes: str | None = None
    photo_source_path: str | None = None
    admission_no: str | None = None


@dataclass(frozen=True, slots=True)
class StudentUpdate:
    """Partial update payload for editing an existing student."""

    first_name: str | None = None
    last_name: str | None = None
    dob: str | None = None
    gender: str | None = None
    blood_group: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    medical_notes: str | None = None
    photo_source_path: str | None = None


@dataclass(frozen=True, slots=True)
class StudentProfile:
    """Aggregated single-call view model for the student profile screen."""

    student: Student
    guardians: tuple[Guardian, ...] = field(default_factory=tuple)
    siblings: tuple[Student, ...] = field(default_factory=tuple)
