"""Phase 13 exit tests: dashboard KPIs, class-wise fee defaulters with parent phone, audited CSV/XLSX exports."""

from __future__ import annotations

from pathlib import Path
import secrets
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.events import EventBus
from core.exceptions import PermissionDenied
from db.engine import ConnectionFactory
from db.migrator import run_migrations
from db.seed.seed_admin import DEFAULT_ADMIN_PASSWORD, DEFAULT_ADMIN_USERNAME, seed_admin
from models.enums import RoleCode
from models.fee import FeeHeadInput
from models.guardian import GuardianCreate
from models.student import StudentCreate
from models.user import UserCreate
from security.key_manager import KeyManager
from services.academic_setup_service import AcademicSetupService
from services.audit_service import AuditService
from services.auth_service import AuthService
from services.dashboard_service import DashboardService
from services.enrollment_service import EnrollmentService
from services.export_service import ExportService
from services.fee_service import FeeService
from services.guardian_service import GuardianService
from services.report_service import ReportService
from services.student_service import StudentService
from services.user_service import UserService


class TestPhase13DashboardAndReports(unittest.TestCase):
    """Verify dashboard KPIs, fee defaulter parent-phone report, and audited CSV/Excel exports."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.db_factory = ConnectionFactory(self.tmp_dir / "phase13.db")
        self.bus = EventBus()
        self.key_mgr = KeyManager(master_key=secrets.token_bytes(32))

        run_migrations(self.db_factory)
        seed_admin(self.db_factory)
        self.auth = AuthService(self.db_factory, self.bus)
        self.users = UserService(self.db_factory, self.bus)
        self.admin = self.auth.authenticate(DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)
        self.teacher = self.users.create_user(
            self.admin,
            UserCreate("rep.teacher", "Report Teacher", "StrongPass2026!", RoleCode.TEACHER),
        )

        self.academics = AcademicSetupService(self.db_factory, self.bus)
        self.students = StudentService(
            self.db_factory, files_dir=self.tmp_dir / "files", bus=self.bus, key_manager=self.key_mgr
        )
        self.guardians = GuardianService(self.db_factory, self.bus)
        self.enrollments = EnrollmentService(self.db_factory, self.bus)
        self.fees = FeeService(self.db_factory, self.bus)
        self.dashboard = DashboardService(self.db_factory)
        self.reports = ReportService(self.db_factory)
        self.exports = ExportService(self.db_factory, self.bus)
        self.audit = AuditService(self.db_factory, self.bus)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_dashboard_kpis_defaulter_report_and_audited_exports(self) -> None:
        ay = self.academics.create_academic_year(
            self.admin, name="2026-27", start_date="2026-04-01", end_date="2027-03-31"
        )
        cls = self.academics.create_class(self.admin, name="Class 5", grade_order=5)
        sec = self.academics.create_section(self.admin, class_id=cls.id, name="A")

        st = self.students.create(self.admin, StudentCreate(first_name="Rohan", last_name="Gupta"))
        self.guardians.add_guardian(
            self.admin,
            st.id,
            GuardianCreate(full_name="Suresh Gupta", phone="9876501111", is_primary=True),
        )
        self.enrollments.enroll(self.admin, student_id=st.id, academic_year_id=ay.id, section_id=sec.id)

        struct = self.fees.build_structure(
            self.admin,
            academic_year_id=ay.id,
            class_id=cls.id,
            name="Class 5 Std",
            components=[FeeHeadInput("Tuition", 500000, "2026-04-10")],
        )
        self.fees.assign_to_student(self.admin, student_id=st.id, structure_id=struct.id)

        kpi = self.dashboard.summary(self.admin)
        self.assertEqual(kpi.active_students, 1)
        self.assertEqual(kpi.total_due_paise, 500000)

        # Class-wise fee defaulter with parent phone
        res = self.reports.run_report(
            self.admin, "fee_defaulters_with_guardian_phone", academic_year_id=ay.id, as_of_date="2026-05-01"
        )
        self.assertEqual(len(res.rows), 1)
        self.assertEqual(res.rows[0]["parent_phone"], "9876501111")

        # Audited CSV & XLSX export
        csv_out = self.exports.export_csv(
            self.admin,
            report_key=res.key,
            columns=res.columns,
            rows=res.rows,
            output_path=self.tmp_dir / "defaulters.csv",
        )
        xlsx_out = self.exports.export_xlsx(
            self.admin,
            report_key=res.key,
            columns=res.columns,
            rows=res.rows,
            output_path=self.tmp_dir / "defaulters.xlsx",
        )
        self.assertTrue(csv_out.exists())
        self.assertTrue(xlsx_out.exists())

        # Unauthorized teacher export denied + audited
        with self.assertRaises(PermissionDenied):
            self.exports.export_csv(
                self.teacher,
                report_key=res.key,
                columns=res.columns,
                rows=res.rows,
                output_path=self.tmp_dir / "forbidden.csv",
            )

        logs = self.audit.list_recent(self.admin, limit=20)
        export_logs = [e for e in logs if e.action == "DATA_EXPORTED"]
        self.assertEqual(len(export_logs), 2)


if __name__ == "__main__":
    unittest.main()
