"""Class, section, and teacher allocation domain models."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SchoolClass:
    """Grade level such as Class 1 through Class 12."""

    id: int
    name: str
    grade_order: int


@dataclass(frozen=True, slots=True)
class Section:
    """Named division inside a class (e.g. Class 5 - A)."""

    id: int
    class_id: int
    class_name: str
    name: str
    capacity: int = 60
    class_teacher_user_id: int | None = None

    @property
    def label(self) -> str:
        return f"{self.class_name}-{self.name}"


@dataclass(frozen=True, slots=True)
class TeacherAllocation:
    """Links a teacher user to a specific section and subject for an academic year."""

    id: int
    academic_year_id: int
    section_id: int
    section_label: str
    subject_id: int
    subject_name: str
    teacher_user_id: int
    teacher_name: str
