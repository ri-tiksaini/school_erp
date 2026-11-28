"""Student enrollment and section roster models."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Enrollment:
    """Single historical or active enrollment span for a student."""

    id: int
    student_id: int
    academic_year_id: int
    section_id: int
    section_label: str
    roll_no: int | None
    status: str
    enrolled_on: str
    ended_on: str | None = None
    transfer_reason: str | None = None


@dataclass(frozen=True, slots=True)
class EnrollmentRow:
    """Joined roster row used by Attendance, Marks, and Section Roster screens."""

    enrollment_id: int
    student_id: int
    admission_no: str
    full_name: str
    section_id: int
    section_label: str
    roll_no: int | None
    status: str
