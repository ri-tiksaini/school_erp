"""Phase 4 exit tests: <50ms FTS5 lookup across 5,000 students, barcode scan, RBAC/section scoping."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import secrets
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.events import EventBus
from db.engine import ConnectionFactory
from db.migrator import run_migrations
from db.seed.seed_admin import DEFAULT_ADMIN_PASSWORD, DEFAULT_ADMIN_USERNAME, seed_admin
from models.enums import RoleCode
from models.staff import StaffCreate
from models.student import StudentCreate
from models.user import UserCreate
from security.key_manager import KeyManager
from services.auth_service import AuthService
from services.search_service import SearchService
from services.staff_service import StaffService
from services.student_service import StudentService
from services.user_service import UserService


class TestPhase4QuickLookupExitCriteria(unittest.TestCase):
    """Verify FTS5 sub-50ms search, barcode scan resolution, event auto-indexing, and scoping."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.db_factory = ConnectionFactory(self.tmp_dir / "phase4.db")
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
        self.staff = StaffService(
            self.db_factory, files_dir=self.files_dir, bus=self.bus, key_manager=self.key_mgr
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_exit_5000_students_3char_query_under_50ms_and_barcode_scan(self) -> None:
        rows = [
            {
                "first_name": f"Aarav{i}" if i == 2500 else f"Student{i}",
                "last_name": f"Family{i % 200}",
                "phone": f"98111{i:05d}",
                "admission_date": "2026-04-01",
            }
            for i in range(1, 5001)
        ]
        report = self.students.bulk_create(self.admin, rows)
        self.assertEqual(report.created_count, 5000)

        # 3-character FTS5 prefix query across 5,000 indexed students
        t0 = time.perf_counter()
        hits = self.search.quick(self.admin, "Aar", limit=10)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        self.assertLess(elapsed_ms, 50.0)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].title, "Aarav2500 Family100")

        # USB barcode scanner sends admission_no + newline
        scanned = self.search.exact(self.admin, f"{hits[0].identifier}\r\n")
        self.assertIsNotNone(scanned)
        assert scanned is not None
        self.assertEqual(scanned.entity_id, hits[0].entity_id)

        # Recent lookup history
        self.search.remember(self.admin, scanned)
        recent = self.search.recent(self.admin, limit=5)
        self.assertEqual([r.entity_id for r in recent], [scanned.entity_id])

    def test_event_auto_indexing_and_teacher_section_scoping(self) -> None:
        s1 = self.students.create(self.admin, StudentCreate(first_name="Kabir", last_name="Verma"))
        s2 = self.students.create(self.admin, StudentCreate(first_name="Kabir", last_name="Singh"))
        self.staff.create(
            self.admin, StaffCreate(full_name="Kabir Mentor", department="Science")
        )

        # Post-commit events indexed both students and staff automatically
        admin_hits = self.search.quick(self.admin, "Kab", limit=10)
        self.assertEqual(len(admin_hits), 3)

        # Assign s1 -> section 10, s2 -> section 20
        self.search.set_student_section(s1.id, 10)
        self.search.set_student_section(s2.id, 20)

        teacher_base = self.users.create_user(
            self.admin,
            UserCreate(
                username="sec10.teacher",
                full_name="Section 10 Teacher",
                password="StrongPassword2026!",
                role_code=RoleCode.TEACHER,
            ),
        )
        # Teacher with no assigned sections sees 0 hits
        self.assertEqual(self.search.quick(teacher_base, "Kab", limit=10), [])

        # Teacher assigned to section 10 sees ONLY s1 (no s2, no staff)
        scoped_teacher = replace(teacher_base, assigned_section_ids=(10,))
        scoped_hits = self.search.quick(scoped_teacher, "Kab", limit=10)
        self.assertEqual(len(scoped_hits), 1)
        self.assertEqual(scoped_hits[0].entity_type, "student")
        self.assertEqual(scoped_hits[0].entity_id, s1.id)


if __name__ == "__main__":
    unittest.main()
