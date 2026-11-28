"""Pure grading math, scheme validation, CBSE best-of-N, weighted averages, and class ranking."""

from __future__ import annotations

from collections.abc import Sequence

from core.exceptions import NotFoundError, ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.class_repository import ClassRepository
from db.repositories.enrollment_repository import EnrollmentRepository
from db.repositories.exam_repository import ExamRepository
from db.repositories.mark_repository import MarkRepository
from models.exam import GradeBand
from models.mark import ClassRank, ExamResult, SubjectResult
from models.user import User

SCHEMES: dict[str, tuple[GradeBand, ...]] = {
    "CBSE_10": (
        GradeBand(91.0, 100.0, "A1", 10.0),
        GradeBand(81.0, 91.0, "A2", 9.0),
        GradeBand(71.0, 81.0, "B1", 8.0),
        GradeBand(61.0, 71.0, "B2", 7.0),
        GradeBand(51.0, 61.0, "C1", 6.0),
        GradeBand(41.0, 51.0, "C2", 5.0),
        GradeBand(33.0, 41.0, "D", 4.0),
        GradeBand(0.0, 33.0, "E", 0.0),
    ),
    "GPA_4": (
        GradeBand(90.0, 100.0, "A", 4.0),
        GradeBand(80.0, 90.0, "B", 3.0),
        GradeBand(70.0, 80.0, "C", 2.0),
        GradeBand(60.0, 70.0, "D", 1.0),
        GradeBand(0.0, 60.0, "F", 0.0),
    ),
    "LETTER": (
        GradeBand(85.0, 100.0, "A", 4.0),
        GradeBand(70.0, 85.0, "B", 3.0),
        GradeBand(55.0, 70.0, "C", 2.0),
        GradeBand(35.0, 55.0, "D", 1.0),
        GradeBand(0.0, 35.0, "F", 0.0),
    ),
    "PERCENTAGE": (
        GradeBand(33.0, 100.0, "PASS", 10.0),
        GradeBand(0.0, 33.0, "FAIL", 0.0),
    ),
}


def validate_grade_scheme(bands: Sequence[GradeBand]) -> None:
    """Verify a grading scheme covers 0..100 continuously with zero overlaps and zero gaps."""
    if not bands:
        raise ValidationError("Grade scheme must define at least one band.")
    ordered = sorted(bands, key=lambda b: b.min_pct)
    if abs(ordered[0].min_pct - 0.0) > 1e-6:
        raise ValidationError("Grade scheme must start at 0.0%.")
    if abs(ordered[-1].max_pct - 100.0) > 1e-6:
        raise ValidationError("Grade scheme must end at 100.0%.")

    for idx, band in enumerate(ordered):
        if band.max_pct <= band.min_pct:
            raise ValidationError(f"Invalid band {band.grade}: max_pct must exceed min_pct.")
        if idx > 0:
            prev = ordered[idx - 1]
            if band.min_pct < prev.max_pct - 1e-6:
                raise ValidationError(
                    f"Overlapping grade bands: {prev.grade} ({prev.max_pct}) and {band.grade} ({band.min_pct})."
                )
            if band.min_pct > prev.max_pct + 1e-6:
                raise ValidationError(
                    f"Gap in grade bands between {prev.grade} ({prev.max_pct}) and {band.grade} ({band.min_pct})."
                )


def compute_subject_grade(
    percentage: float, scheme: str | Sequence[GradeBand] = "CBSE_10"
) -> tuple[str, float]:
    """Map a 0..100 percentage to (grade_label, gpa_points)."""
    bands = SCHEMES[scheme] if isinstance(scheme, str) else scheme
    clamped = min(max(0.0, percentage), 100.0)
    ordered = sorted(bands, key=lambda b: b.min_pct, reverse=True)
    for band in ordered:
        if clamped >= band.min_pct:
            return band.grade, band.gpa_points
    return ordered[-1].grade, ordered[-1].gpa_points


def apply_best_of(subject_results: Sequence[SubjectResult], n: int) -> list[SubjectResult]:
    """Select the top-N subjects by percentage (e.g. CBSE best-of-5)."""
    if n <= 0 or n >= len(subject_results):
        return list(subject_results)
    ranked = sorted(subject_results, key=lambda s: (s.percentage, s.total_marks), reverse=True)
    return ranked[:n]


def weighted_average(components: Sequence[tuple[float, float]]) -> float:
    """Compute weighted average from (score_pct, weight) tuples."""
    total_weight = sum(w for _, w in components)
    if total_weight <= 0:
        raise ValidationError("Sum of weights must be greater than zero.")
    return round(sum(score * w for score, w in components) / total_weight, 2)


class GradingService:
    """Computes individual student ExamResults and section-wide competition ClassRanks."""

    def __init__(self, db_factory: ConnectionFactory) -> None:
        self._db_factory = db_factory
        self._exams = ExamRepository()
        self._marks = MarkRepository()
        self._enrollments = EnrollmentRepository()
        self._classes = ClassRepository()

    def compute_section_results(
        self,
        actor: User | None,
        *,
        exam_id: int,
        academic_year_id: int,
        section_id: int,
    ) -> list[ExamResult]:
        """Compute ExamResults for every active student in a section in one batch read."""
        require(actor, Perm.STUDENT_VIEW)
        conn = self._db_factory.open()
        try:
            exam = self._exams.get_by_id(conn, exam_id)
            if exam is None:
                raise NotFoundError(f"Exam {exam_id} not found.")
            sections = [s for s in self._classes.list_sections(conn) if s.id == section_id]
            if not sections:
                raise NotFoundError(f"Section {section_id} not found.")
            sec = sections[0]
            exam_subjects = self._exams.list_exam_subjects(
                conn, exam_id=exam_id, class_id=sec.class_id
            )
            roster = self._enrollments.roster_for_section(
                conn, academic_year_id=academic_year_id, section_id=section_id
            )
            marks_map = self._marks.get_section_marks(
                conn, exam_id=exam_id, student_ids=[r.student_id for r in roster]
            )
        finally:
            conn.close()

        scheme = SCHEMES.get(exam.grading_scheme, SCHEMES["CBSE_10"])
        results: list[ExamResult] = []
        for student in roster:
            student_marks = marks_map.get(student.student_id, {})
            sub_results: list[SubjectResult] = []
            for es in exam_subjects:
                row = student_marks.get(es.subject_id)
                is_absent = bool(row["is_absent"]) if row is not None else False
                theory = 0.0 if (row is None or is_absent) else float(row["theory_marks"])
                practical = 0.0 if (row is None or is_absent) else float(row["practical_marks"])
                total = round(theory + practical, 2)
                max_m = es.max_total
                pct = round((total / max_m) * 100.0, 2) if max_m > 0 else 0.0
                grade, gpa_pt = compute_subject_grade(pct, scheme)
                passed = (not is_absent) and (total >= es.pass_marks)
                sub_results.append(
                    SubjectResult(
                        subject_id=es.subject_id,
                        subject_code=es.subject_code,
                        subject_name=es.subject_name,
                        theory_marks=theory,
                        practical_marks=practical,
                        total_marks=total,
                        max_marks=max_m,
                        percentage=pct,
                        grade="AB" if is_absent else grade,
                        gpa_points=0.0 if is_absent else gpa_pt,
                        passed=passed,
                        is_absent=is_absent,
                    )
                )

            counted = (
                apply_best_of(sub_results, exam.best_of_n)
                if exam.best_of_n is not None
                else sub_results
            )
            total_obt = round(sum(s.total_marks for s in counted), 2)
            total_max = round(sum(s.max_marks for s in counted), 2)
            overall_pct = round((total_obt / total_max) * 100.0, 2) if total_max > 0 else 0.0
            overall_gpa = (
                round(sum(s.gpa_points for s in counted) / len(counted), 2) if counted else 0.0
            )
            overall_grade, _ = compute_subject_grade(overall_pct, scheme)
            all_passed = all(s.passed for s in counted) if counted else False

            results.append(
                ExamResult(
                    exam_id=exam.id,
                    exam_name=exam.name,
                    term=exam.term,
                    student_id=student.student_id,
                    admission_no=student.admission_no,
                    student_name=student.full_name,
                    section_label=sec.label,
                    roll_no=student.roll_no,
                    subjects=tuple(sub_results),
                    total_obtained=total_obt,
                    total_max=total_max,
                    percentage=overall_pct,
                    gpa=overall_gpa,
                    overall_grade=overall_grade,
                    passed=all_passed,
                    best_of_applied=exam.best_of_n,
                )
            )
        return results

    def class_ranks(
        self,
        actor: User | None,
        *,
        exam_id: int,
        academic_year_id: int,
        section_id: int,
    ) -> list[ClassRank]:
        """Rank students in a section using standard competition ranking (ties share rank)."""
        results = self.compute_section_results(
            actor, exam_id=exam_id, academic_year_id=academic_year_id, section_id=section_id
        )
        ordered = sorted(
            results,
            key=lambda r: (r.percentage, r.total_obtained, -r.student_id),
            reverse=True,
        )
        ranks: list[ClassRank] = []
        current_rank = 0
        prev_key: tuple[float, float] | None = None
        for idx, res in enumerate(ordered, start=1):
            key = (res.percentage, res.total_obtained)
            if key != prev_key:
                current_rank = idx
                prev_key = key
            ranks.append(
                ClassRank(
                    rank=current_rank,
                    student_id=res.student_id,
                    admission_no=res.admission_no,
                    student_name=res.student_name,
                    total_obtained=res.total_obtained,
                    total_max=res.total_max,
                    percentage=res.percentage,
                    gpa=res.gpa,
                    overall_grade=res.overall_grade,
                )
            )
        return ranks
