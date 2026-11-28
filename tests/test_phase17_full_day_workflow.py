"""Phase 17 exit test: clean-machine full-day offline workflow + packaging & PDF manual verification."""

from __future__ import annotations

from datetime import date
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
from models.attendance import AttendanceEntry
from models.fee import FeeHeadInput
from models.mark import MarkEntry
from models.student import StudentCreate
from printing.builders.receipt_pdf import build_receipt_pdf
from security.key_manager import KeyManager
from services.academic_setup_service import AcademicSetupService
from services.attendance_service import AttendanceService
from services.auth_service import AuthService
from services.backup_service import BackupService
from services.dashboard_service import DashboardService
from services.enrollment_service import EnrollmentService
from services.exam_service import ExamService
from services.export_service import ExportService
from services.fee_service import FeeService
from services.payment_service import PaymentService
from services.report_service import ReportService
from services.search_service import SearchService
from services.student_service import StudentService
from workers.report_worker import generate_report_cards_batch

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestPhase17FullDayOfflineWorkflow(unittest.TestCase):
    """Simulate a complete clean-machine school day offline from bootstrap to encrypted backup."""

    def test_exit_clean_machine_full_day_workflow_and_packaging_artifacts(self) -> None:
        # 1. Verify packaging & documentation deliverables exist
        self.assertTrue((PROJECT_ROOT / "packaging" / "school_erp.spec").exists())
        self.assertTrue((PROJECT_ROOT / "packaging" / "school_erp.desktop").exists())
        self.assertTrue((PROJECT_ROOT / "docs" / "ADMIN_MANUAL.md").exists())
        self.assertTrue(
            (PROJECT_ROOT / "docs" / "TEACHER_QUICK_START.pdf").read_bytes().startswith(b"%PDF-")
        )
        self.assertTrue(
            (PROJECT_ROOT / "docs" / "BACKUP_RECOVERY_GUIDE.pdf").read_bytes().startswith(b"%PDF-")
        )

        # 2. Clean-machine offline workflow
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            db_factory = ConnectionFactory(tmp_dir / "school.db")
            files_dir = tmp_dir / "files"
            backups_dir = tmp_dir / "backups"
            exports_dir = tmp_dir / "exports"
            bus = EventBus()
            key_mgr = KeyManager(master_key=secrets.token_bytes(32))

            run_migrations(db_factory)
            seed_admin(db_factory)
            search = SearchService(db_factory, bus)
            search.attach_event_listeners(bus)

            admin = AuthService(db_factory, bus).authenticate(
                DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD
            )
            academics = AcademicSetupService(db_factory, bus)
            ay = academics.create_academic_year(
                admin, name="2026-27", start_date="2026-04-01", end_date="2027-03-31"
            )
            cls = academics.create_class(admin, name="Class 10", grade_order=10)
            sec = academics.create_section(admin, class_id=cls.id, name="A")
            sub = academics.create_subject(admin, code="MATH", name="Mathematics")

            students = StudentService(db_factory, files_dir=files_dir, bus=bus, key_manager=key_mgr)
            st = students.create(admin, StudentCreate(first_name="Aarav", last_name="Mehta"))
            EnrollmentService(db_factory, bus).enroll(
                admin, student_id=st.id, academic_year_id=ay.id, section_id=sec.id
            )

            # Quick lookup
            self.assertEqual(len(search.quick(admin, "Aar")), 1)

            # Attendance
            AttendanceService(db_factory, bus).mark_bulk(
                admin,
                academic_year_id=ay.id,
                section_id=sec.id,
                att_date=date.today().isoformat(),
                entries=[AttendanceEntry(student_id=st.id, status="P")],
            )

            # Exam & Report Card PDF
            exams = ExamService(db_factory, bus)
            ex = exams.create_exam(admin, academic_year_id=ay.id, name="Unit Test 1")
            exams.configure_subject(admin, exam_id=ex.id, class_id=cls.id, subject_id=sub.id)
            exams.enter_marks_bulk(
                admin,
                exam_id=ex.id,
                class_id=cls.id,
                entries=[MarkEntry(student_id=st.id, subject_id=sub.id, theory_marks=74, practical_marks=19)],
            )
            pdfs = generate_report_cards_batch(
                db_factory,
                admin,
                exam_id=ex.id,
                academic_year_id=ay.id,
                section_id=sec.id,
                output_dir=exports_dir / "cards",
                school_name="Sunrise Public School",
                bus=bus,
            )
            self.assertEqual(len(pdfs), 1)

            # Fee collection & Receipt PDF
            fees = FeeService(db_factory, bus)
            struct = fees.build_structure(
                admin,
                academic_year_id=ay.id,
                class_id=cls.id,
                name="Std",
                components=[FeeHeadInput("Tuition", 500000, "2026-04-15")],
            )
            fees.assign_to_student(admin, student_id=st.id, structure_id=struct.id)
            rcpt = PaymentService(db_factory, bus).collect(
                admin, student_id=st.id, academic_year_id=ay.id, amount_paise=500000, mode="CASH"
            )
            rcpt_pdf = build_receipt_pdf(
                exports_dir / "receipt.pdf",
                school_name="Sunrise Public School",
                receipt=rcpt,
                student_name=st.full_name,
                admission_no=st.admission_no,
            )
            self.assertTrue(rcpt_pdf.read_bytes().startswith(b"%PDF-"))

            # Dashboard KPIs + Audited CSV export
            kpi = DashboardService(db_factory).summary(admin)
            self.assertEqual(kpi.active_students, 1)
            self.assertEqual(kpi.today_collection_paise, 500000)
            rep = ReportService(db_factory).run_report(admin, "student_strength_by_class", academic_year_id=ay.id)
            ExportService(db_factory, bus).export_csv(
                admin, report_key=rep.key, columns=rep.columns, rows=rep.rows, output_path=exports_dir / "strength.csv"
            )

            # End-of-day encrypted backup + verify
            bkp_svc = BackupService(
                db_factory, files_dir=files_dir, backups_dir=backups_dir, bus=bus, key_manager=key_mgr
            )
            bkp = bkp_svc.run_if_overdue(max_age_hours=24)
            self.assertIsNotNone(bkp)
            assert bkp is not None
            self.assertTrue(bkp_svc.verify(bkp.path))


if __name__ == "__main__":
    unittest.main()
