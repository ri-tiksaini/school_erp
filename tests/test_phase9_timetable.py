"""Phase 9 exit tests: hard section/teacher/room clash rejection, substitutions, and ReportLab PDFs."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.events import EventBus
from core.exceptions import ConflictError
from db.engine import ConnectionFactory
from db.migrator import run_migrations
from db.seed.seed_admin import DEFAULT_ADMIN_PASSWORD, DEFAULT_ADMIN_USERNAME, seed_admin
from models.enums import RoleCode
from models.user import UserCreate
from printing.builders.timetable_pdf import build_timetable_pdf
from services.academic_setup_service import AcademicSetupService
from services.auth_service import AuthService
from services.timetable_service import TimetableService
from services.user_service import UserService


class TestPhase9TimetableExitCriteria(unittest.TestCase):
    """Verify every forced section, teacher, room, and substitution clash is rejected."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.db_factory = ConnectionFactory(self.tmp_dir / "phase9.db")
        self.bus = EventBus()

        run_migrations(self.db_factory)
        seed_admin(self.db_factory)
        self.auth = AuthService(self.db_factory, self.bus)
        self.users = UserService(self.db_factory, self.bus)
        self.admin = self.auth.authenticate(DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)
        self.t1 = self.users.create_user(
            self.admin,
            UserCreate("t1.math", "Teacher One", "StrongPass2026!", RoleCode.TEACHER),
        )
        self.t2 = self.users.create_user(
            self.admin,
            UserCreate("t2.sci", "Teacher Two", "StrongPass2026!", RoleCode.TEACHER),
        )
        self.t3 = self.users.create_user(
            self.admin,
            UserCreate("t3.free", "Teacher Free", "StrongPass2026!", RoleCode.TEACHER),
        )

        self.academics = AcademicSetupService(self.db_factory, self.bus)
        self.tt = TimetableService(self.db_factory, self.bus)

        self.ay = self.academics.create_academic_year(
            self.admin, name="2026-27", start_date="2026-04-01", end_date="2027-03-31"
        )
        cls = self.academics.create_class(self.admin, name="Class 9", grade_order=9)
        self.sec_a = self.academics.create_section(self.admin, class_id=cls.id, name="A")
        self.sec_b = self.academics.create_section(self.admin, class_id=cls.id, name="B")
        self.math = self.academics.create_subject(self.admin, code="MATH", name="Mathematics")
        self.sci = self.academics.create_subject(self.admin, code="SCI", name="Science")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_exit_all_forced_clashes_rejected_and_substitutions_and_pdfs_work(self) -> None:
        # Valid Mon P1 for Class 9-A with t1 in Room LAB-1
        slot1 = self.tt.assign_slot(
            self.admin,
            academic_year_id=self.ay.id,
            section_id=self.sec_a.id,
            day_of_week=1,
            period_no=1,
            subject_id=self.math.id,
            teacher_user_id=self.t1.id,
            room_no="LAB-1",
        )
        # Valid Mon P1 for Class 9-B with t2 in Room 102
        self.tt.assign_slot(
            self.admin,
            academic_year_id=self.ay.id,
            section_id=self.sec_b.id,
            day_of_week=1,
            period_no=1,
            subject_id=self.sci.id,
            teacher_user_id=self.t2.id,
            room_no="102",
        )

        # 1. Forced SECTION clash (Class 9-A already has Mon P1)
        with self.assertRaises(ConflictError):
            self.tt.assign_slot(
                self.admin,
                academic_year_id=self.ay.id,
                section_id=self.sec_a.id,
                day_of_week=1,
                period_no=1,
                subject_id=self.sci.id,
                teacher_user_id=self.t3.id,
                room_no="103",
            )

        # 2. Forced TEACHER clash (t1 already teaches Class 9-A at Mon P1)
        sec_c = self.academics.create_section(self.admin, class_id=self.sec_a.class_id, name="C")
        with self.assertRaises(ConflictError):
            self.tt.assign_slot(
                self.admin,
                academic_year_id=self.ay.id,
                section_id=sec_c.id,
                day_of_week=1,
                period_no=1,
                subject_id=self.math.id,
                teacher_user_id=self.t1.id,
                room_no="104",
            )

        # 3. Forced ROOM clash (LAB-1 already booked at Mon P1)
        with self.assertRaises(ConflictError):
            self.tt.assign_slot(
                self.admin,
                academic_year_id=self.ay.id,
                section_id=sec_c.id,
                day_of_week=1,
                period_no=1,
                subject_id=self.sci.id,
                teacher_user_id=self.t3.id,
                room_no="LAB-1",
            )

        # 4. Substitution on Monday 2026-11-30: busy t2 rejected, free t3 succeeds
        with self.assertRaises(ConflictError):
            self.tt.assign_substitution(
                self.admin,
                slot_id=slot1.id,
                sub_date="2026-11-30",
                substitute_teacher_user_id=self.t2.id,
                reason="Medical leave",
            )

        sub = self.tt.assign_substitution(
            self.admin,
            slot_id=slot1.id,
            sub_date="2026-11-30",
            substitute_teacher_user_id=self.t3.id,
            reason="Medical leave",
        )
        self.assertEqual(sub.substitute_teacher_user_id, self.t3.id)

        # 5. Export both section-wise and teacher-wise timetable PDFs
        sec_pdf = self.tmp_dir / "sec_tt.pdf"
        t_pdf = self.tmp_dir / "teacher_tt.pdf"
        build_timetable_pdf(
            sec_pdf,
            school_name="Sunrise Public School",
            title="Class 9-A Timetable",
            slots=self.tt.section_timetable(self.admin, academic_year_id=self.ay.id, section_id=self.sec_a.id),
        )
        build_timetable_pdf(
            t_pdf,
            school_name="Sunrise Public School",
            title="Teacher One Timetable",
            slots=self.tt.teacher_timetable(self.admin, academic_year_id=self.ay.id, teacher_user_id=self.t1.id),
            show_section=True,
        )
        self.assertTrue(sec_pdf.read_bytes().startswith(b"%PDF-"))
        self.assertTrue(t_pdf.read_bytes().startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
