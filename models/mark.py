"""Marks entry, computed exam results, and class rank dataclasses."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class MarkEntry:
    """Raw theory/practical mark submitted for one student and subject."""

    student_id: int
    subject_id: int
    theory_marks: float
    practical_marks: float = 0.0
    is_absent: bool = False
    remarks: str = ""


@dataclass(frozen=True, slots=True)
class SubjectResult:
    """Computed subject score, percentage, grade, and pass flag."""

    subject_id: int
    subject_code: str
    subject_name: str
    theory_marks: float
    practical_marks: float
    total_marks: float
    max_marks: float
    percentage: float
    grade: str
    gpa_points: float
    passed: bool
    is_absent: bool = False


@dataclass(frozen=True, slots=True)
class ExamResult:
    """Complete computed report card payload for one student in one exam."""

    exam_id: int
    exam_name: str
    term: str
    student_id: int
    admission_no: str
    student_name: str
    section_label: str
    roll_no: int | None
    subjects: tuple[SubjectResult, ...] = field(default_factory=tuple)
    total_obtained: float = 0.0
    total_max: float = 0.0
    percentage: float = 0.0
    gpa: float = 0.0
    overall_grade: str = ""
    passed: bool = True
    best_of_applied: int | None = None


@dataclass(frozen=True, slots=True)
class ClassRank:
    """Ranked standing of a student within a section for an exam."""

    rank: int
    student_id: int
    admission_no: str
    student_name: str
    total_obtained: float
    total_max: float
    percentage: float
    gpa: float
    overall_grade: str
