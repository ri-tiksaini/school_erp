"""Phase 10 exit tests: 200-staff payroll run, exact LOP totals, immutable historical payslip reprint."""

from __future__ import annotations

from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.events import EventBus
from core.exceptions import ConflictError
from db.engine import ConnectionFactory
from db.migrator import run_migrations
from db.seed.seed_admin import DEFAULT_ADMIN_PASSWORD, DEFAULT_ADMIN_USERNAME, seed_admin
from models.staff import StaffCreate
from printing.builders.payslip_pdf import build_payslip_pdf
from security.key_manager import KeyManager
from services.auth_service import AuthService
from services.leave_service import LeaveService
from services.payroll_service import PayrollService
from services.staff_service import StaffService


class TestPhase10PayrollExitCriteria(unittest.TestCase):
    """Verify 200-staff payroll totals, LWP deductions, and identical historical payslip reprints."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.db_factory = ConnectionFactory(self.tmp_dir / "phase10.db")
        self.bus = EventBus()
        self.key_mgr = KeyManager(master_key=secrets.token_bytes(32))

        run_migrations(self.db_factory)
        seed_admin(self.db_factory)
        self.auth = AuthService(self.db_factory, self.bus)
        self.admin = self.auth.authenticate(DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)

        self.staff = StaffService(
            self.db_factory, files_dir=self.tmp_dir / "files", bus=self.bus, key_manager=self.key_mgr
        )
        self.leaves = LeaveService(self.db_factory, self.bus)
        self.payroll = PayrollService(self.db_factory, self.bus)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_exit_200_staff_payroll_and_identical_historical_payslip_reprint(self) -> None:
        staff_members = []
        for i in range(1, 201):
            member = self.staff.create(
                self.admin,
                StaffCreate(
                    full_name=f"Employee {i:03d}",
                    department="Academics" if i % 2 == 0 else "Admin",
                    designation="Teacher",
                ),
            )
            self.payroll.set_salary_structure(
                self.admin,
                staff_id=member.id,
                basic_paise=3_000_000,      # ₹ 30,000.00
                allowances_paise=1_000_000, # ₹ 10,000.00 (gross ₹ 40,000.00)
                deductions_paise=200_000,   # ₹ 2,000.00
            )
            staff_members.append(member)

        # Staff #1 takes 2 days approved unpaid LWP in Nov 2026 (30-day month)
        req_id = self.leaves.apply_leave(
            self.admin,
            staff_id=staff_members[0].id,
            leave_type="LWP",
            start_date="2026-11-10",
            end_date="2026-11-11",
            reason="Personal travel",
        )
        self.leaves.decide_leave(self.admin, request_id=req_id, approve=True)

        run = self.payroll.run_month(self.admin, month="2026-11")
        self.assertEqual(run.staff_count, 200)

        # Duplicate payroll run for same month must fail
        with self.assertRaises(ConflictError):
            self.payroll.run_month(self.admin, month="2026-11")

        slips = self.payroll.list_payslips(self.admin, "2026-11")
        self.assertEqual(len(slips), 200)
        self.assertEqual(sum(s.gross_paise for s in slips), run.total_gross_paise)
        self.assertEqual(sum(s.net_paise for s in slips), run.total_net_paise)

        # Verify LOP math for staff #1: (4_000_000 * 2) // 30 = 266_666 paise
        first_slip = self.payroll.get_payslip(
            self.admin, month="2026-11", staff_id=staff_members[0].id
        )
        self.assertEqual(first_slip.unpaid_leave_days, 2)
        self.assertEqual(first_slip.lop_deduction_paise, (4_000_000 * 2) // 30)
        self.assertEqual(
            first_slip.net_paise, 4_000_000 - 200_000 - ((4_000_000 * 2) // 30)
        )

        # Change staff #1 salary later -> historical Nov 2026 payslip MUST remain identical!
        self.payroll.set_salary_structure(
            self.admin,
            staff_id=staff_members[0].id,
            basic_paise=9_000_000,
            allowances_paise=0,
            deductions_paise=0,
        )
        reprinted_slip = self.payroll.get_payslip(
            self.admin, month="2026-11", staff_id=staff_members[0].id
        )
        self.assertEqual(reprinted_slip, first_slip)

        # SQLite trigger prevents tampering with finalized payslips
        conn = self.db_factory.open()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("UPDATE payslips SET net_paise = 0 WHERE id = ?;", (first_slip.id,))
        finally:
            conn.close()

        # Generate real ReportLab payslip PDF
        out_pdf = self.tmp_dir / "payslip.pdf"
        build_payslip_pdf(
            out_pdf,
            school_name="Sunrise Public School",
            payslip=reprinted_slip,
            generated_by="admin",
        )
        self.assertTrue(out_pdf.read_bytes().startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
