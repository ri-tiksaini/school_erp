"""Phase 12 exit tests: notices + acks, offline outbox, calendar-holiday sync, encrypted health records."""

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
from models.enums import RoleCode
from models.student import StudentCreate
from models.user import UserCreate
from security.key_manager import KeyManager
from services.academic_setup_service import AcademicSetupService
from services.auth_service import AuthService
from services.calendar_service import CalendarService
from services.health_service import HealthService
from services.notice_service import NoticeService
from services.student_service import StudentService
from services.user_service import UserService


class TestPhase12CommsAndHealth(unittest.TestCase):
    """Verify notice acks, offline outbox, calendar holiday sync, and encrypted health records."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.db_factory = ConnectionFactory(self.tmp_dir / "phase12.db")
        self.bus = EventBus()
        self.key_mgr = KeyManager(master_key=secrets.token_bytes(32))

        run_migrations(self.db_factory)
        seed_admin(self.db_factory)
        self.auth = AuthService(self.db_factory, self.bus)
        self.users = UserService(self.db_factory, self.bus)
        self.admin = self.auth.authenticate(DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)
        self.teacher = self.users.create_user(
            self.admin,
            UserCreate("comm.teacher", "Comm Teacher", "StrongPass2026!", RoleCode.TEACHER),
        )

        self.academics = AcademicSetupService(self.db_factory, self.bus)
        self.students = StudentService(
            self.db_factory, files_dir=self.tmp_dir / "files", bus=self.bus, key_manager=self.key_mgr
        )
        self.notices = NoticeService(self.db_factory, self.bus)
        self.calendar = CalendarService(self.db_factory, self.bus)
        self.health = HealthService(self.db_factory, bus=self.bus, key_manager=self.key_mgr)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_notices_acks_outbox_calendar_and_encrypted_health(self) -> None:
        nid = self.notices.publish(
            self.admin, title="Winter Uniform Notice", body="Effective Nov 15.", audience="ALL"
        )
        self.notices.acknowledge(self.teacher, nid)
        self.notices.acknowledge(self.teacher, nid)  # idempotent
        listed = self.notices.list_notices(self.admin)
        self.assertEqual(listed[0].ack_count, 1)

        # Offline outbox queueing
        self.notices.queue_message(
            self.admin, recipient="9876543210", body="PTM tomorrow at 10 AM.", channel="SMS"
        )
        outbox = self.notices.list_outbox(self.admin)
        self.assertEqual(len(outbox), 1)
        self.assertEqual(outbox[0].status, "QUEUED")

        # Calendar HOLIDAY syncs with school_holidays
        ay = self.academics.create_academic_year(
            self.admin, name="2026-27", start_date="2026-04-01", end_date="2027-03-31"
        )
        self.calendar.add_event(
            self.admin,
            academic_year_id=ay.id,
            title="Republic Day",
            event_type="HOLIDAY",
            start_date="2027-01-26",
        )
        events = self.calendar.list_events(self.teacher, ay.id)
        self.assertEqual(len(events), 1)

        # Encrypted health record: plaintext hidden in SQLite, visible to admin, masked for teacher
        student = self.students.create(self.admin, StudentCreate(first_name="Diya", last_name="Verma"))
        self.health.add_record(
            self.admin,
            student_id=student.id,
            record_type="ALLERGY",
            summary="Severe asthma — inhaler kept in nurse office",
        )
        conn = self.db_factory.open()
        try:
            raw_col = conn.execute("SELECT summary_encrypted FROM health_records LIMIT 1;").fetchone()[0]
            self.assertTrue(str(raw_col).startswith("enc:v1:"))
            self.assertNotIn("asthma", str(raw_col))
        finally:
            conn.close()

        admin_recs = self.health.list_for_student(self.admin, student.id)
        teacher_recs = self.health.list_for_student(self.teacher, student.id)
        self.assertIn("asthma", admin_recs[0].summary)
        self.assertTrue(teacher_recs[0].summary.startswith("****"))


if __name__ == "__main__":
    unittest.main()
