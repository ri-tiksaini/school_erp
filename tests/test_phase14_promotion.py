"""Phase 14 exit tests: 5,000-student single-tx promotion, fee carry-forward, 24h rollback, TC/Bonafide/Character PDFs."""

from __future__ import annotations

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
from models.fee import FeeHeadInput
from printing.builders.transfer_certificate_pdf import build_certificate_pdf
from security.key_manager import KeyManager
from services.academic_setup_service import AcademicSetupService
from services.auth_service import AuthService
from services.enrollment_service import EnrollmentService
from services.fee_service import FeeService
from services.promotion_service import PromotionService
from services.student_service import StudentService


class TestPhase14PromotionExitCriteria(unittest.TestCase):
    """Verify 5,000-student promotion, fee carry-forward, clean 24h rollback, and certificate PDFs."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.db_factory = ConnectionFactory(self.tmp_dir / "phase14.db")
        self.bus = EventBus()
        self.key_mgr = KeyManager(master_key=secrets.token_bytes(32))

        run_migrations(self.db_factory)
        seed_admin(self.db_factory)
        self.auth = AuthService(self.db_factory, self.bus)
        self.admin = self.auth.authenticate(DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)

        self.academics = AcademicSetupService(self.db_factory, self.bus)
        self.students = StudentService(
            self.db_factory, files_dir=self.tmp_dir / "files", bus=self.bus, key_manager=self.key_mgr
        )
        self.enrollments = EnrollmentService(self.db_factory, self.bus)
        self.fees = FeeService(self.db_factory, self.bus)
        self.promo = PromotionService(self.db_factory, self.bus)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_exit_promote_5000_students_carry_forward_fees_and_rollback_cleanly(self) -> None:
        y1 = self.academics.create_academic_year(
            self.admin, name="2026-27", start_date="2026-04-01", end_date="2027-03-31", is_current=True
        )
        y2 = self.academics.create_academic_year(
            self.admin, name="2027-28", start_date="2027-04-01", end_date="2028-03-31", is_current=False
        )

        sections = []
        class1_id = 0
        for g in range(1, 13):
            cls = self.academics.create_class(self.admin, name=f"Class {g}", grade_order=g)
            if g == 1:
                class1_id = cls.id
            for sec_name in ("A", "B"):
                sections.append(self.academics.create_section(self.admin, class_id=cls.id, name=sec_name, capacity=300))

        self.students.bulk_create(
            self.admin, [{"first_name": f"Promo{i}", "last_name": "Student"} for i in range(1, 5001)]
        )
        all_students = self.students.list_students(self.admin)
        assignments = [(s.id, sections[idx % len(sections)].id) for idx, s in enumerate(all_students)]
        self.enrollments.bulk_enroll(
            self.admin, academic_year_id=y1.id, assignments=assignments, enrolled_on="2026-04-01"
        )

        # Assign ₹ 2,500.00 unpaid balance to first student in y1
        struct = self.fees.build_structure(
            self.admin,
            academic_year_id=y1.id,
            class_id=class1_id,
            name="Arrears Test",
            components=[FeeHeadInput("Tuition", 250000, "2026-04-15")],
        )
        first_student_id = all_students[0].id
        held_student_id = all_students[1].id
        self.fees.assign_to_student(self.admin, student_id=first_student_id, structure_id=struct.id)

        # 1. Dry-run preview
        plan = self.promo.preview(
            self.admin, from_year_id=y1.id, to_year_id=y2.id, hold_back_student_ids=[held_student_id]
        )
        self.assertEqual(len(plan.items), 5000)
        self.assertEqual(plan.held_back_count, 1)
        self.assertGreater(plan.graduated_count, 400)
        self.assertEqual(plan.carry_forward_total_paise, 250000)

        # 2. Execute all 5,000 promotions in one transaction
        res = self.promo.execute(self.admin, plan, effective_date="2027-04-01")
        self.assertEqual(res.promoted_count + res.graduated_count + res.held_back_count, 5000)
        self.assertEqual(len(self.promo.list_alumni(self.admin)), res.graduated_count)
        self.assertEqual(
            self.fees.total_due(self.admin, student_id=first_student_id, academic_year_id=y2.id),
            250000,
        )

        # 3. Rollback cleanly within 24h
        self.promo.rollback(self.admin, res.batch_id)
        self.assertEqual(len(self.promo.list_alumni(self.admin)), 0)
        self.assertEqual(
            self.fees.total_due(self.admin, student_id=first_student_id, academic_year_id=y2.id),
            0,
        )
        restored_plan = self.promo.preview(self.admin, from_year_id=y1.id, to_year_id=y2.id)
        self.assertEqual(len(restored_plan.items), 5000)

        # 4. Generate TC, Bonafide, and Character certificate PDFs
        for ctype in ("TC", "BONAFIDE", "CHARACTER"):
            pdf_out = self.tmp_dir / f"cert_{ctype}.pdf"
            build_certificate_pdf(
                pdf_out,
                school_name="Sunrise Public School",
                cert_type=ctype,
                cert_no=f"{ctype}/2026-27/001",
                student_name="Aarav Sharma",
                admission_no="2026-0001",
                dob="2014-05-12",
                section_label="Class 10-A",
                issue_date="2026-11-26",
            )
            self.assertTrue(pdf_out.read_bytes().startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
