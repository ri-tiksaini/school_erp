"""Phase 16 exit test: 20 simultaneous LAN clients marking attendance & collecting fees with zero lock errors or duplicate receipts."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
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
from security.key_manager import KeyManager
from server.api_routes import ApiRouter
from server.lan_server import ThreadedLanHttpServer
from server.remote_client import RemoteLanClient
from services.academic_setup_service import AcademicSetupService
from services.auth_service import AuthService
from services.enrollment_service import EnrollmentService
from services.fee_service import FeeService
from services.student_service import StudentService


class TestPhase16LanServerExitCriteria(unittest.TestCase):
    """Verify 20 simultaneous HTTP LAN clients with zero lock errors and zero duplicate receipt numbers."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.db_factory = ConnectionFactory(self.tmp_dir / "phase16.db")
        self.files_dir = self.tmp_dir / "files"
        self.bus = EventBus()
        self.key_mgr = KeyManager(master_key=secrets.token_bytes(32))

        run_migrations(self.db_factory)
        seed_admin(self.db_factory)
        self.auth = AuthService(self.db_factory, self.bus)
        self.admin = self.auth.authenticate(DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)

        self.academics = AcademicSetupService(self.db_factory, self.bus)
        self.students = StudentService(
            self.db_factory, files_dir=self.files_dir, bus=self.bus, key_manager=self.key_mgr
        )
        self.enrollments = EnrollmentService(self.db_factory, self.bus)
        self.fees = FeeService(self.db_factory, self.bus)

        self.ay = self.academics.create_academic_year(
            self.admin, name="2026-27", start_date="2026-04-01", end_date="2027-03-31"
        )
        cls = self.academics.create_class(self.admin, name="Class 10", grade_order=10)
        self.sec = self.academics.create_section(self.admin, class_id=cls.id, name="A")
        self.students.bulk_create(
            self.admin, [{"first_name": f"LanStudent{i}", "last_name": "Demo"} for i in range(1, 21)]
        )
        self.student_list = self.students.list_students(self.admin)
        self.enrollments.bulk_enroll(
            self.admin,
            academic_year_id=self.ay.id,
            assignments=[(s.id, self.sec.id) for s in self.student_list],
            enrolled_on="2026-04-01",
        )
        struct = self.fees.build_structure(
            self.admin,
            academic_year_id=self.ay.id,
            class_id=cls.id,
            name="LAN Fee",
            components=[FeeHeadInput("Tuition", 500000, "2026-04-15")],
        )
        for s in self.student_list:
            self.fees.assign_to_student(self.admin, student_id=s.id, structure_id=struct.id)

        router = ApiRouter(
            self.db_factory,
            files_dir=self.files_dir,
            jwt_secret="test-lan-jwt-secret-key",
            bus=self.bus,
            key_manager=self.key_mgr,
        )
        self.server = ThreadedLanHttpServer(router, host="127.0.0.1", port=0)
        self.server.start_background()

    def tearDown(self) -> None:
        self.server.shutdown()
        self._tmp.cleanup()

    def test_exit_20_simultaneous_lan_clients_zero_locks_and_unique_receipts(self) -> None:
        # Unauthenticated request must fail
        anon = RemoteLanClient(self.server.base_url)
        self.assertEqual(anon.health()["status"], "ok")
        with self.assertRaises(RuntimeError):
            anon.list_students()

        # Login once to obtain a valid JWT, then simulate 20 concurrent LAN clients
        primary = RemoteLanClient(self.server.base_url)
        token = primary.login(DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)

        def _client_workflow(idx: int) -> str:
            client = RemoteLanClient(self.server.base_url)
            client._token = token
            st = self.student_list[idx]
            att_res = client.mark_attendance(
                academic_year_id=self.ay.id,
                section_id=self.sec.id,
                att_date="2026-10-15",
                entries=[{"student_id": st.id, "status": "P"}],
            )
            assert att_res["saved"] == 1
            pay_res = client.collect_payment(
                student_id=st.id,
                academic_year_id=self.ay.id,
                amount_paise=100000,
                mode="UPI",
            )
            return str(pay_res["receipt_no"])

        with ThreadPoolExecutor(max_workers=20) as pool:
            receipts = list(pool.map(_client_workflow, range(20)))

        self.assertEqual(len(receipts), 20)
        self.assertEqual(len(set(receipts)), 20)
        summary = primary.dashboard_summary()
        self.assertEqual(summary["active_students"], 20)
        self.assertEqual(summary["today_collection_paise"], 20 * 100000)


if __name__ == "__main__":
    unittest.main()
