"""Phase 5 exit tests: 12 classes x 4 sections x 8 subjects, 5,000 enrollments, mid-year transfer."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import secrets
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.events import EventBus
from db.engine import ConnectionFactory
from db.migrator import run_migrations
from db.seed.seed_admin import DEFAULT_ADMIN_PASSWORD, DEFAULT_ADMIN_USERNAME, seed_admin
from models.enums import RoleCode
from models.user import UserCreate
from security.key_manager import KeyManager
from services.academic_setup_service import AcademicSetupService
from services.auth_service import AuthService
from services.enrollment_service import EnrollmentService
from services.search_service import SearchService
from services.student_service import StudentService
from services.user_service import UserService


class TestPhase5AcademicExitCriteria(unittest.TestCase):
    """Verify full school academic setup, 5,000 enrollments, and mid-year section transfer."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.db_factory = ConnectionFactory(self.tmp_dir / "phase5.db")
        self.files_dir = self.tmp_dir / "files"
        self.bus = EventBus()
        self.key_mgr = KeyManager(master_key=secrets.token_bytes(32))

        run_migrations(self.db_factory)
        seed_admin(self.db_factory)
        self.auth = AuthService(self.db_factory, self.bus)
        self.users = UserService(self.db_factory, self.bus)
        self.admin = self.auth.authenticate(DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)

        self.search = SearchService(self.db_factory, self.bus)
        self.search.attach_event_listeners(self.bus)
        self.students = StudentService(
            self.db_factory, files_dir=self.files_dir, bus=self.bus, key_manager=self.key_mgr
        )
        self.academics = AcademicSetupService(self.db_factory, self.bus)
        self.enrollments = EnrollmentService(self.db_factory, self.bus)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_exit_full_school_setup_5000_enrollments_and_midyear_transfer(self) -> None:
        # 1. Configure Academic Year, Classes 1-12, 4 sections each (48 sections), 8 subjects
        ay = self.academics.create_academic_year(
            self.admin, name="2026-27", start_date="2026-04-01", end_date="2027-03-31"
        )
        subjects = [
            self.academics.create_subject(self.admin, code=code, name=name)
            for code, name in (
                ("ENG", "English"),
                ("HIN", "Hindi"),
                ("MATH", "Mathematics"),
                ("SCI", "Science"),
                ("SST", "Social Studies"),
                ("COMP", "Computer Science"),
                ("ART", "Art"),
                ("PE", "Physical Education"),
            )
        ]
        self.assertEqual(len(subjects), 8)

        all_sections = []
        for grade in range(1, 13):
            cls = self.academics.create_class(self.admin, name=f"Class {grade}", grade_order=grade)
            for sub in subjects:
                self.academics.assign_subject_to_class(self.admin, class_id=cls.id, subject_id=sub.id)
            for sec_name in ("A", "B", "C", "D"):
                all_sections.append(
                    self.academics.create_section(self.admin, class_id=cls.id, name=sec_name, capacity=120)
                )

        self.assertEqual(len(all_sections), 48)
        self.assertEqual(len(self.academics.list_class_subjects(1)), 8)

        # Allocate a teacher to section 1 (Class 1-A)
        teacher = self.users.create_user(
            self.admin,
            UserCreate(
                username="math.teacher",
                full_name="Math Teacher",
                password="StrongPassword2026!",
                role_code=RoleCode.TEACHER,
            ),
        )
        self.academics.allocate_teacher(
            self.admin,
            academic_year_id=ay.id,
            section_id=all_sections[0].id,
            subject_id=subjects[2].id,
            teacher_user_id=teacher.id,
        )
        self.assertEqual(len(self.academics.list_teacher_allocations(ay.id)), 1)

        # 2. Create and enroll all 5,000 students across the 48 sections
        student_rows = [
            {"first_name": f"Learner{i}", "last_name": "Test", "admission_date": "2026-04-01"}
            for i in range(1, 5001)
        ]
        report = self.students.bulk_create(self.admin, student_rows)
        self.assertEqual(report.created_count, 5000)

        created_students = self.students.list_students(self.admin)
        assignments = [
            (student.id, all_sections[idx % len(all_sections)].id)
            for idx, student in enumerate(created_students)
        ]
        enrolled_count = self.enrollments.bulk_enroll(
            self.admin, academic_year_id=ay.id, assignments=assignments, enrolled_on="2026-04-05"
        )
        self.assertEqual(enrolled_count, 5000)

        # 3. Transfer one student mid-year from Class 1-A to Class 1-B without losing history
        sec_a = all_sections[0]
        sec_b = all_sections[1]
        roster_a = self.enrollments.roster_for_section(
            self.admin, academic_year_id=ay.id, section_id=sec_a.id
        )
        target_student_id = roster_a[0].student_id

        new_enr = self.enrollments.transfer_section(
            self.admin,
            student_id=target_student_id,
            academic_year_id=ay.id,
            new_section_id=sec_b.id,
            effective_date="2026-09-15",
            reason="Parent requested section change",
        )
        self.assertEqual(new_enr.section_id, sec_b.id)
        self.assertEqual(new_enr.status, "ACTIVE")

        history = self.enrollments.history_for_student(self.admin, target_student_id)
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0].status, "TRANSFERRED")
        self.assertEqual(history[0].ended_on, "2026-09-15")
        self.assertEqual(history[1].status, "ACTIVE")
        self.assertEqual(history[1].section_id, sec_b.id)

        # Verify post-commit event updated search_index.section_id to sec_b
        scoped_teacher = replace(teacher, assigned_section_ids=(sec_b.id,))
        hits = self.search.quick(scoped_teacher, roster_a[0].admission_no, limit=5)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].entity_id, target_student_id)


if __name__ == "__main__":
    unittest.main()
