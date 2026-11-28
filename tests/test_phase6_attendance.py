"""Phase 6 exit tests: 60-student bulk mark, holiday/future/lock guards, exact defaulters, monthly PDF."""

from __future__ import annotations

from datetime import date
from pathlib import Path
import secrets
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.events import EventBus
from core.exceptions import PermissionDenied, ValidationError
from db.engine import ConnectionFactory
from db.migrator import run_migrations
from db.seed.seed_admin import DEFAULT_ADMIN_PASSWORD, DEFAULT_ADMIN_USERNAME, seed_admin
from models.attendance import AttendanceEntry
from models.enums import RoleCode
from models.user import UserCreate
from printing.builders.attendance_sheet_pdf import build_attendance_grid_pdf
from security.key_manager import KeyManager
from services.academic_setup_service import AcademicSetupService
from services.attendance_service import AttendanceService
from services.auth_service import AuthService
from services.enrollment_service import EnrollmentService
from services.student_service import StudentService
from services.user_service import UserService


class TestPhase6AttendanceExitCriteria(unittest.TestCase):
    """Verify 60-student marking, holiday/lock enforcement, exact defaulter math, and monthly grid PDF."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.db_factory = ConnectionFactory(self.tmp_dir / "phase6.db")
        self.bus = EventBus()
        self.key_mgr = KeyManager(master_key=secrets.token_bytes(32))

        run_migrations(self.db_factory)
        seed_admin(self.db_factory)
        self.auth = AuthService(self.db_factory, self.bus)
        self.users = UserService(self.db_factory, self.bus)
        self.admin = self.auth.authenticate(DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)
        self.teacher = self.users.create_user(
            self.admin,
            UserCreate(
                username="att.teacher",
                full_name="Class Teacher",
                password="StrongPassword2026!",
                role_code=RoleCode.TEACHER,
            ),
        )

        self.students = StudentService(
            self.db_factory, files_dir=self.tmp_dir / "files", bus=self.bus, key_manager=self.key_mgr
        )
        self.academics = AcademicSetupService(self.db_factory, self.bus)
        self.enrollments = EnrollmentService(self.db_factory, self.bus)
        self.attendance = AttendanceService(self.db_factory, self.bus)

        self.ay = self.academics.create_academic_year(
            self.admin, name="2026-27", start_date="2026-04-01", end_date="2027-03-31"
        )
        cls = self.academics.create_class(self.admin, name="Class 6", grade_order=6)
        self.sec = self.academics.create_section(self.admin, class_id=cls.id, name="A", capacity=70)

        rows = [{"first_name": f"Pupil{i:02d}", "last_name": "Demo"} for i in range(1, 61)]
        self.students.bulk_create(self.admin, rows)
        all_students = self.students.list_students(self.admin)
        self.enrollments.bulk_enroll(
            self.admin,
            academic_year_id=self.ay.id,
            assignments=[(s.id, self.sec.id) for s in all_students],
            enrolled_on="2026-04-01",
        )
        self.roster = self.enrollments.roster_for_section(
            self.admin, academic_year_id=self.ay.id, section_id=self.sec.id
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_exit_60_students_defaulter_math_and_monthly_pdf(self) -> None:
        ref_today = date(2026, 10, 20)
        # Mark 5 days: student[0] gets 3/5 (60%, defaulter), student[1] gets 4/5 (80%, L counts as attended), rest 5/5 (100%)
        days = ["2026-10-01", "2026-10-02", "2026-10-03", "2026-10-05", "2026-10-06"]
        for day_idx, d in enumerate(days):
            entries = []
            for r_idx, row in enumerate(self.roster):
                if r_idx == 0 and day_idx in (0, 1):
                    st = "A"
                elif r_idx == 1 and day_idx == 0:
                    st = "A"
                elif r_idx == 1 and day_idx == 1:
                    st = "L"
                else:
                    st = "P"
                entries.append(AttendanceEntry(student_id=row.student_id, status=st))
            saved = self.attendance.mark_bulk(
                self.teacher,
                academic_year_id=self.ay.id,
                section_id=self.sec.id,
                att_date=d,
                entries=entries,
                today=ref_today,
            )
            self.assertEqual(saved, 60)

        self.assertEqual(
            self.attendance.percentage(
                self.teacher,
                student_id=self.roster[0].student_id,
                start_date="2026-10-01",
                end_date="2026-10-31",
            ),
            60.0,
        )
        self.assertEqual(
            self.attendance.percentage(
                self.teacher,
                student_id=self.roster[1].student_id,
                start_date="2026-10-01",
                end_date="2026-10-31",
            ),
            80.0,
        )

        defaulters = self.attendance.defaulters(
            self.teacher,
            academic_year_id=self.ay.id,
            section_id=self.sec.id,
            threshold=75.0,
            month="2026-10",
        )
        self.assertEqual([d.student_id for d in defaulters], [self.roster[0].student_id])
        self.assertEqual(defaulters[0].percentage, 60.0)

        # Generate landscape ReportLab monthly attendance PDF
        grid = self.attendance.monthly_grid(
            self.teacher, academic_year_id=self.ay.id, section_id=self.sec.id, month="2026-10"
        )
        out_pdf = self.tmp_dir / "monthly_grid.pdf"
        build_attendance_grid_pdf(
            out_pdf, school_name="Sunrise Public School", grid=grid, generated_by="admin"
        )
        self.assertTrue(out_pdf.exists())
        self.assertTrue(out_pdf.read_bytes().startswith(b"%PDF-"))

    def test_future_date_holiday_and_day_lock_guards(self) -> None:
        ref_today = date(2026, 10, 10)
        sample_entry = [AttendanceEntry(student_id=self.roster[0].student_id, status="P")]

        # Future date rejected
        with self.assertRaises(ValidationError):
            self.attendance.mark_bulk(
                self.teacher,
                academic_year_id=self.ay.id,
                section_id=self.sec.id,
                att_date="2026-10-11",
                entries=sample_entry,
                today=ref_today,
            )

        # Holiday rejected
        self.attendance.add_holiday(self.admin, holiday_date="2026-10-02", title="Gandhi Jayanti")
        with self.assertRaises(ValidationError):
            self.attendance.mark_bulk(
                self.teacher,
                academic_year_id=self.ay.id,
                section_id=self.sec.id,
                att_date="2026-10-02",
                entries=sample_entry,
                today=ref_today,
            )

        # Locked day blocks teacher, allows admin with reason
        self.attendance.lock_day(self.admin, "2026-10-08")
        with self.assertRaises(PermissionDenied):
            self.attendance.mark_bulk(
                self.teacher,
                academic_year_id=self.ay.id,
                section_id=self.sec.id,
                att_date="2026-10-08",
                entries=sample_entry,
                today=ref_today,
            )

        saved = self.attendance.mark_bulk(
            self.admin,
            academic_year_id=self.ay.id,
            section_id=self.sec.id,
            att_date="2026-10-08",
            entries=sample_entry,
            reason="Late medical certificate update",
            today=ref_today,
        )
        self.assertEqual(saved, 1)


if __name__ == "__main__":
    unittest.main()
