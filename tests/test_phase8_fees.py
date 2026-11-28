"""Phase 8 exit tests: 1,000 randomized financial invariant scenarios, 10 concurrent threads, reversals, receipt PDF."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
import random
import secrets
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.events import EventBus
from db.engine import ConnectionFactory
from db.migrator import run_migrations
from db.seed.seed_admin import DEFAULT_ADMIN_PASSWORD, DEFAULT_ADMIN_USERNAME, seed_admin
from models.fee import FeeHeadInput
from models.student import StudentCreate
from printing.builders.receipt_pdf import build_receipt_pdf
from security.key_manager import KeyManager
from services.academic_setup_service import AcademicSetupService
from services.auth_service import AuthService
from services.fee_service import FeeService
from services.payment_service import PaymentService
from services.student_service import StudentService


class TestPhase8FeesAndPaymentsExitCriteria(unittest.TestCase):
    """Verify exact-paisa ledger invariants, concurrent BEGIN IMMEDIATE receipt safety, and reversals."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.db_factory = ConnectionFactory(self.tmp_dir / "phase8.db")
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
        self.fees = FeeService(self.db_factory, self.bus)
        self.payments = PaymentService(self.db_factory, self.bus)

        self.ay = self.academics.create_academic_year(
            self.admin, name="2026-27", start_date="2026-04-01", end_date="2027-03-31"
        )
        self.cls = self.academics.create_class(self.admin, name="Class 8", grade_order=8)
        self.structure = self.fees.build_structure(
            self.admin,
            academic_year_id=self.ay.id,
            class_id=self.cls.id,
            name="Standard 2026-27",
            components=[
                FeeHeadInput("Tuition Q1", 600000, "2026-04-15", late_fee_per_day_paise=500),
                FeeHeadInput("Tuition Q2", 600000, "2026-07-15", late_fee_per_day_paise=500),
                FeeHeadInput("Lab Fee", 150000, "2026-04-15", late_fee_per_day_paise=0, is_proratable=False),
            ],
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _assert_ledger_invariant(self, student_id: int) -> None:
        lg = self.fees.ledger(self.admin, student_id=student_id, academic_year_id=self.ay.id)
        # Invariant 1: head-wise accounting balance
        self.assertEqual(
            lg.total_billed_paise,
            lg.total_paid_on_heads_paise + lg.total_concession_paise + lg.total_balance_paise,
        )
        # Invariant 2 (plan3.md): billed = paid + concession + balance - credit
        self.assertEqual(
            lg.total_billed_paise,
            lg.net_cash_collected_paise
            + lg.total_concession_paise
            + lg.total_balance_paise
            - lg.credit_balance_paise,
        )

    def test_exit_1000_randomized_financial_scenarios_balance_to_exact_paisa(self) -> None:
        rng = random.Random(20261126)
        student = self.students.create(self.admin, StudentCreate(first_name="Ledger", last_name="Audit"))
        self.fees.assign_to_student(self.admin, student_id=student.id, structure_id=self.structure.id)
        self._assert_ledger_invariant(student.id)

        active_receipts: list[str] = []
        current_day = date(2026, 4, 15)

        for step in range(1000):
            lg = self.fees.ledger(self.admin, student_id=student.id, academic_year_id=self.ay.id)
            action = rng.choice(["pay", "pay", "waive", "late_fee", "apply_credit", "refund", "cancel"])

            if action == "pay":
                amt = rng.randint(100, 300000)
                mode = rng.choice(["CASH", "UPI", "BANK_TRANSFER", "CARD"])
                r = self.payments.collect(
                    self.admin,
                    student_id=student.id,
                    academic_year_id=self.ay.id,
                    amount_paise=amt,
                    mode=mode,
                )
                active_receipts.append(r.receipt_no)
            elif action == "waive":
                open_rows = [row for row in lg.rows if row.balance_paise > 0]
                if open_rows:
                    row = rng.choice(open_rows)
                    amt = rng.randint(1, min(50000, row.balance_paise))
                    self.fees.waive(self.admin, ledger_id=row.id, amount_paise=amt, reason="Scholarship")
            elif action == "late_fee":
                current_day += timedelta(days=rng.randint(0, 3))
                self.fees.apply_late_fee(self.admin, as_of_date=current_day.isoformat())
                # Calling twice on the same date must be 100% idempotent
                second_add = self.fees.apply_late_fee(self.admin, as_of_date=current_day.isoformat())
                self.assertEqual(second_add, 0)
            elif action == "apply_credit" and lg.credit_balance_paise > 0:
                self.payments.apply_credit(
                    self.admin, student_id=student.id, academic_year_id=self.ay.id
                )
            elif action == "refund" and lg.credit_balance_paise > 0:
                amt = rng.randint(1, lg.credit_balance_paise)
                self.payments.refund(
                    self.admin,
                    student_id=student.id,
                    academic_year_id=self.ay.id,
                    amount_paise=amt,
                    reason="Excess refund",
                )
            elif action == "cancel" and active_receipts:
                rcpt_no = active_receipts.pop(rng.randrange(len(active_receipts)))
                try:
                    self.payments.cancel_receipt(self.admin, receipt_no=rcpt_no, reason="Wrong entry")
                except Exception:
                    pass

            if step % 25 == 0 or step == 999:
                self._assert_ledger_invariant(student.id)

    def test_exit_10_concurrent_threads_zero_duplicate_receipts_and_immutability(self) -> None:
        student = self.students.create(self.admin, StudentCreate(first_name="Concurrent", last_name="Cashier"))
        self.fees.assign_to_student(self.admin, student_id=student.id, structure_id=self.structure.id)

        def _collect_one(idx: int) -> str:
            svc = PaymentService(self.db_factory)
            r = svc.collect(
                self.admin,
                student_id=student.id,
                academic_year_id=self.ay.id,
                amount_paise=10000,
                mode="CASH" if idx % 2 == 0 else "UPI",
            )
            return r.receipt_no

        with ThreadPoolExecutor(max_workers=10) as pool:
            receipt_nos = list(pool.map(_collect_one, range(50)))

        self.assertEqual(len(receipt_nos), 50)
        self.assertEqual(len(set(receipt_nos)), 50)

        # Verify SQLite blocks deleting any payment row directly
        conn = self.db_factory.open()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("DELETE FROM payments WHERE receipt_no = ?;", (receipt_nos[0],))
        finally:
            conn.close()

        # Verify Day Book & ReportLab receipt PDF
        daybook = self.payments.day_book(self.admin)
        self.assertEqual(daybook.total_net_paise, 50 * 10000)
        self.assertEqual(daybook.receipt_count, 50)

        # Generate a real ReportLab receipt PDF
        sample_receipt = self.payments.collect(
            self.admin,
            student_id=student.id,
            academic_year_id=self.ay.id,
            amount_paise=25000,
            mode="UPI",
        )
        out_pdf = self.tmp_dir / "receipt.pdf"
        build_receipt_pdf(
            out_pdf,
            school_name="Sunrise Public School",
            receipt=sample_receipt,
            student_name=student.full_name,
            admission_no=student.admission_no,
            generated_by="admin",
        )
        self.assertTrue(out_pdf.exists())
        self.assertTrue(out_pdf.read_bytes().startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
