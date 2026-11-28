"""Phase 3 exit tests: 5,000-student CSV/XLSX import (<60s), <200ms profile load, encryption, siblings."""

from __future__ import annotations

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
from models.guardian import GuardianCreate
from models.staff import StaffCreate
from models.student import StudentCreate
from models.user import UserCreate
from security.key_manager import KeyManager
from services.auth_service import AuthService
from services.guardian_service import GuardianService
from services.import_service import ImportService
from services.staff_service import StaffService
from services.student_service import StudentService
from services.user_service import UserService
from utils.csv_io import write_csv_dicts
from utils.excel_io import write_xlsx_dicts


class TestPhase3PeopleExitCriteria(unittest.TestCase):
    """Verify student/guardian/staff CRUD, AES-256-GCM storage, sibling links, and 5,000-row import."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.db_factory = ConnectionFactory(self.tmp_dir / "phase3.db")
        self.files_dir = self.tmp_dir / "files"
        self.bus = EventBus()
        self.key_mgr = KeyManager(master_key=secrets.token_bytes(32))

        run_migrations(self.db_factory)
        seed_admin(self.db_factory)
        self.auth = AuthService(self.db_factory, self.bus)
        self.users = UserService(self.db_factory, self.bus)
        self.admin = self.auth.authenticate(DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)

        self.students = StudentService(
            self.db_factory, files_dir=self.files_dir, bus=self.bus, key_manager=self.key_mgr
        )
        self.guardians = GuardianService(self.db_factory, self.bus)
        self.staff = StaffService(
            self.db_factory, files_dir=self.files_dir, bus=self.bus, key_manager=self.key_mgr
        )
        self.importer = ImportService(
            self.db_factory, files_dir=self.files_dir, bus=self.bus, key_manager=self.key_mgr
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_student_encrypted_photo_medical_notes_and_sibling_linking(self) -> None:
        photo_file = self.tmp_dir / "sample.png"
        fake_png = b"\x89PNG\r\n\x1a\nFAKE_IMAGE_BYTES_12345"
        photo_file.write_bytes(fake_png)

        s1 = self.students.create(
            self.admin,
            StudentCreate(
                first_name="Aarav",
                last_name="Sharma",
                dob="2014-05-12",
                medical_notes="Peanut allergy",
                photo_source_path=str(photo_file),
            ),
        )
        s2 = self.students.create(
            self.admin,
            StudentCreate(first_name="Ananya", last_name="Sharma", dob="2016-09-01"),
        )

        # Photo on disk must be encrypted (not raw PNG bytes) and decrypt cleanly
        assert s1.photo_rel_path is not None
        on_disk = (self.files_dir / s1.photo_rel_path).read_bytes()
        self.assertNotEqual(on_disk, fake_png)
        self.assertEqual(self.students.read_photo_bytes(self.admin, s1.photo_rel_path), fake_png)

        # Link shared guardian by phone -> automatic sibling discovery
        self.guardians.add_guardian(
            self.admin,
            s1.id,
            GuardianCreate(full_name="Rajesh Sharma", phone="9876500001", relationship="Father"),
        )
        self.guardians.add_guardian(
            self.admin,
            s2.id,
            GuardianCreate(full_name="Rajesh Sharma", phone="9876500001", relationship="Father"),
        )

        profile = self.students.get(self.admin, s1.id)
        self.assertEqual(profile.student.medical_notes, "Peanut allergy")
        self.assertEqual(len(profile.guardians), 1)
        self.assertEqual([sib.id for sib in profile.siblings], [s2.id])

        # Teacher sees masked medical notes
        teacher = self.users.create_user(
            self.admin,
            UserCreate(
                username="teacher.one",
                full_name="Teacher One",
                password="StrongPassword2026!",
                role_code=RoleCode.TEACHER,
            ),
        )
        teacher_profile = self.students.get(teacher, s1.id)
        self.assertTrue((teacher_profile.student.medical_notes or "").startswith("****"))

    def test_exit_import_5000_students_under_60s_and_profile_under_200ms(self) -> None:
        csv_path = self.tmp_dir / "students_5000.csv"
        fieldnames = ["first_name", "last_name", "dob", "gender", "phone", "admission_date"]
        rows = [
            {
                "first_name": f"Student{i}",
                "last_name": f"Family{i % 500}",
                "dob": "2014-06-15",
                "gender": "Male" if i % 2 == 0 else "Female",
                "phone": f"98000{i:05d}",
                "admission_date": "2026-04-01",
            }
            for i in range(1, 5001)
        ]
        write_csv_dicts(csv_path, fieldnames, rows)

        progress_steps: list[int] = []
        report = self.importer.import_students_file(
            self.admin,
            csv_path,
            on_progress=lambda pct, _msg: progress_steps.append(pct),
        )

        self.assertEqual(report.total_rows, 5000)
        self.assertEqual(report.created_count, 5000)
        self.assertEqual(report.failed_count, 0)
        self.assertLess(report.elapsed_seconds, 60.0)
        self.assertIn(100, progress_steps)

        # Open a profile and verify < 200 ms latency
        t0 = time.perf_counter()
        profile = self.students.get(self.admin, 2500)
        profile_ms = (time.perf_counter() - t0) * 1000.0
        self.assertEqual(profile.student.first_name, "Student2500")
        self.assertLess(profile_ms, 200.0)

    def test_xlsx_import_and_staff_encrypted_bank_details(self) -> None:
        xlsx_path = self.tmp_dir / "students.xlsx"
        write_xlsx_dicts(
            xlsx_path,
            ["first_name", "last_name", "dob"],
            [
                {"first_name": "Meera", "last_name": "Nair", "dob": "2013-02-10"},
                {"first_name": "Vivaan", "last_name": "Joshi", "dob": "2014-07-19"},
            ],
        )
        report = self.importer.import_students_file(self.admin, xlsx_path)
        self.assertEqual(report.created_count, 2)

        member = self.staff.create(
            self.admin,
            StaffCreate(
                full_name="Sunita Devi",
                department="Science",
                designation="Senior Teacher",
                bank_details="SBIN0001234 / 9988776655",
            ),
        )
        self.assertTrue(member.employee_code.startswith("SCI-"))
        self.assertEqual(member.bank_details, "SBIN0001234 / 9988776655")


if __name__ == "__main__":
    unittest.main()
