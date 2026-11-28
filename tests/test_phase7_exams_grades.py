"""Phase 7 exit tests: 60 students x 8 subjects, exact GPA/rank math, best-of-5, and 60 batch PDFs."""

from __future__ import annotations

from pathlib import Path
import secrets
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.events import EventBus
from core.exceptions import ValidationError
from db.engine import ConnectionFactory
from db.migrator import run_migrations
from db.seed.seed_admin import DEFAULT_ADMIN_PASSWORD, DEFAULT_ADMIN_USERNAME, seed_admin
from models.exam import GradeBand
from models.mark import MarkEntry, SubjectResult
from security.key_manager import KeyManager
from services.academic_setup_service import AcademicSetupService
from services.auth_service import AuthService
from services.enrollment_service import EnrollmentService
from services.exam_service import ExamService
from services.grading_service import (
    SCHEMES,
    GradingService,
    apply_best_of,
    validate_grade_scheme,
    weighted_average,
)
from services.student_service import StudentService
from workers.report_worker import generate_report_cards_batch


class TestPhase7ExamsAndGradesExitCriteria(unittest.TestCase):
    """Verify grading scheme validation, best-of-5, 60x8 marks, competition ranks, and 60 batch PDFs."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.db_factory = ConnectionFactory(self.tmp_dir / "phase7.db")
        self.bus = EventBus()
        self.key_mgr = KeyManager(master_key=secrets.token_bytes(32))

        run_migrations(self.db_factory)
        seed_admin(self.db_factory)
        self.auth = AuthService(self.db_factory, self.bus)
        self.admin = self.auth.authenticate(DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)

        self.students = StudentService(
            self.db_factory, files_dir=self.tmp_dir / "files", bus=self.bus, key_manager=self.key_mgr
        )
        self.academics = AcademicSetupService(self.db_factory, self.bus)
        self.enrollments = EnrollmentService(self.db_factory, self.bus)
        self.exams = ExamService(self.db_factory, self.bus)
        self.grading = GradingService(self.db_factory)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_grade_scheme_validation_best_of_and_weighted_average(self) -> None:
        for bands in SCHEMES.values():
            validate_grade_scheme(bands)

        with self.assertRaises(ValidationError):
            validate_grade_scheme([GradeBand(0.0, 50.0, "F", 0.0), GradeBand(60.0, 100.0, "P", 10.0)])

        with self.assertRaises(ValidationError):
            validate_grade_scheme([GradeBand(0.0, 55.0, "F", 0.0), GradeBand(50.0, 100.0, "P", 10.0)])

        self.assertEqual(weighted_average([(80.0, 0.7), (90.0, 0.3)]), 83.0)

        dummy_subs = [
            SubjectResult(i, f"S{i}", f"Sub {i}", float(pct), 0.0, float(pct), 100.0, float(pct), "A1", 10.0, True)
            for i, pct in enumerate((95, 88, 92, 70, 91, 85), start=1)
        ]
        top5 = apply_best_of(dummy_subs, 5)
        self.assertEqual(len(top5), 5)
        self.assertNotIn(70.0, [s.percentage for s in top5])

    def test_exit_60_students_8_subjects_ranks_and_60_batch_report_card_pdfs(self) -> None:
        ay = self.academics.create_academic_year(
            self.admin, name="2026-27", start_date="2026-04-01", end_date="2027-03-31"
        )
        cls = self.academics.create_class(self.admin, name="Class 10", grade_order=10)
        sec = self.academics.create_section(self.admin, class_id=cls.id, name="A", capacity=70)
        subjects = [
            self.academics.create_subject(self.admin, code=f"SUB{i}", name=f"Subject {i}")
            for i in range(1, 9)
        ]

        self.students.bulk_create(
            self.admin,
            [{"first_name": f"Candidate{i:02d}", "last_name": "Ten"} for i in range(1, 61)],
        )
        all_students = self.students.list_students(self.admin)
        self.enrollments.bulk_enroll(
            self.admin,
            academic_year_id=ay.id,
            assignments=[(s.id, sec.id) for s in all_students],
            enrolled_on="2026-04-01",
        )
        roster = self.enrollments.roster_for_section(
            self.admin, academic_year_id=ay.id, section_id=sec.id
        )

        exam = self.exams.create_exam(
            self.admin, academic_year_id=ay.id, name="Annual Exam 2026", grading_scheme="CBSE_10"
        )
        for sub in subjects:
            self.exams.configure_subject(
                self.admin,
                exam_id=exam.id,
                class_id=cls.id,
                subject_id=sub.id,
                max_theory=80.0,
                max_practical=20.0,
                pass_marks=33.0,
            )

        entries: list[MarkEntry] = []
        for idx, row in enumerate(roster):
            if idx in (0, 1):
                th, pr = 75.0, 20.0
            elif idx == 2:
                th, pr = 65.0, 20.0
            else:
                th, pr = float(40 + (idx % 30)), 15.0
            for sub in subjects:
                entries.append(
                    MarkEntry(
                        student_id=row.student_id,
                        subject_id=sub.id,
                        theory_marks=th,
                        practical_marks=pr,
                    )
                )

        saved = self.exams.enter_marks_bulk(
            self.admin, exam_id=exam.id, class_id=cls.id, entries=entries
        )
        self.assertEqual(saved, 480)

        ranks = self.grading.class_ranks(
            self.admin, exam_id=exam.id, academic_year_id=ay.id, section_id=sec.id
        )
        self.assertEqual(len(ranks), 60)
        self.assertEqual(ranks[0].rank, 1)
        self.assertEqual(ranks[1].rank, 1)
        self.assertEqual(ranks[0].percentage, 95.0)
        self.assertEqual(ranks[0].gpa, 10.0)
        self.assertEqual(ranks[0].overall_grade, "A1")
        self.assertEqual(ranks[2].rank, 3)
        self.assertEqual(ranks[2].percentage, 85.0)
        self.assertEqual(ranks[2].gpa, 9.0)
        self.assertEqual(ranks[2].overall_grade, "A2")

        progress_marks: list[int] = []
        pdfs = generate_report_cards_batch(
            self.db_factory,
            self.admin,
            exam_id=exam.id,
            academic_year_id=ay.id,
            section_id=sec.id,
            output_dir=self.tmp_dir / "report_cards",
            school_name="Sunrise Public School",
            bus=self.bus,
            on_progress=lambda pct, _msg: progress_marks.append(pct),
        )
        self.assertEqual(len(pdfs), 60)
        self.assertIn(100, progress_marks)
        for p in (pdfs[0], pdfs[29], pdfs[59]):
            self.assertTrue(p.exists())
            self.assertTrue(p.read_bytes().startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
