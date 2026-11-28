"""Exam and grading-scheme dataclasses."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Exam:
    """Represents a school examination term or assessment."""

    id: int
    academic_year_id: int
    name: str
    term: str
    start_date: str | None = None
    end_date: str | None = None
    grading_scheme: str = "CBSE_10"
    best_of_n: int | None = None
    is_published: bool = False


@dataclass(frozen=True, slots=True)
class ExamSubject:
    """Max theory/practical marks and pass threshold for a subject in an exam."""

    id: int
    exam_id: int
    class_id: int
    subject_id: int
    subject_code: str
    subject_name: str
    max_theory: float
    max_practical: float
    pass_marks: float

    @property
    def max_total(self) -> float:
        return self.max_theory + self.max_practical


@dataclass(frozen=True, slots=True)
class GradeBand:
    """Single non-overlapping percentage band mapping to a letter grade and GPA points."""

    min_pct: float
    max_pct: float
    grade: str
    gpa_points: float
