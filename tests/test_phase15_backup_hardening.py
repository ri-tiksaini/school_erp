"""Phase 15 exit tests: delete live DB -> restore encrypted USB backup -> integrity check + RBAC hardening sweep."""

from __future__ import annotations

from pathlib import Path
import secrets
import shutil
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
from models.student import StudentCreate
from models.user import UserCreate
from security.key_manager import KeyManager
from services.audit_service import AuditService
from services.auth_service import AuthService
from services.backup_service import BackupService
from services.settings_service import SettingsService
from services.student_service import StudentService
from services.user_service import UserService


class TestPhase15BackupAndHardeningExitCriteria(unittest.TestCase):
    """Verify full disaster-recovery restore from encrypted USB backup and RBAC denial auditing."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.db_path = self.tmp_dir / "school.db"
        self.files_dir = self.tmp_dir / "files"
        self.backups_dir = self.tmp_dir / "backups"
        self.usb_dir = self.tmp_dir / "usb_drive"
        self.db_factory = ConnectionFactory(self.db_path)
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
        self.backups = BackupService(
            self.db_factory,
            files_dir=self.files_dir,
            backups_dir=self.backups_dir,
            bus=self.bus,
            key_manager=self.key_mgr,
        )
        self.settings = SettingsService(self.db_factory, self.bus)
        self.audit = AuditService(self.db_factory, self.bus)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_exit_delete_live_db_and_restore_from_encrypted_usb_backup(self) -> None:
        photo_src = self.tmp_dir / "id.png"
        photo_src.write_bytes(b"\x89PNG\r\n\x1a\nRESTORE_ME_BYTES")

        student = self.students.create(
            self.admin,
            StudentCreate(first_name="Disaster", last_name="Recovery", photo_source_path=str(photo_src)),
        )
        self.settings.set(self.admin, key="school_name", value="Sunrise Public School")

        backup = self.backups.run_full(self.admin, label="nightly")
        self.assertTrue(self.backups.verify(backup.path))

        # Copy to simulated USB drive
        usb_backup = self.backups.export_to_external(
            self.admin, backup_path=backup.path, usb_dir=self.usb_dir
        )
        self.assertTrue(self.backups.verify(usb_backup))

        # Tampered copy must fail verification
        tampered = self.tmp_dir / "tampered.erpbackup"
        raw = bytearray(usb_backup.read_bytes())
        raw[-1] ^= 0xFF
        tampered.write_bytes(bytes(raw))
        self.assertFalse(self.backups.verify(tampered))

        # Catastrophic deletion of live DB and encrypted files
        for suffix in ("", "-wal", "-shm"):
            p = Path(f"{self.db_path}{suffix}")
            if p.exists():
                p.unlink()
        shutil.rmtree(self.files_dir, ignore_errors=True)
        self.assertFalse(self.db_path.exists())

        # Restore from USB backup
        self.backups.restore(self.admin, backup_path=usb_backup, confirm_token="RESTORE")
        self.assertTrue(self.db_path.exists())

        restored_profile = self.students.get(self.admin, student.id)
        self.assertEqual(restored_profile.student.full_name, "Disaster Recovery")
        assert restored_profile.student.photo_rel_path is not None
        self.assertEqual(
            self.students.read_photo_bytes(self.admin, restored_profile.student.photo_rel_path),
            b"\x89PNG\r\n\x1a\nRESTORE_ME_BYTES",
        )
        self.assertEqual(self.settings.get_all(self.admin)["school_name"], "Sunrise Public School")

    def test_exit_rbac_hardening_denies_every_forbidden_admin_action_with_audit(self) -> None:
        non_admin_roles = (RoleCode.TEACHER, RoleCode.LIBRARIAN, RoleCode.CLERK, RoleCode.ACCOUNTANT)
        for role in non_admin_roles:
            actor = self.users.create_user(
                self.admin,
                UserCreate(
                    username=f"test.{role.value.lower()}",
                    full_name=f"Test {role.value}",
                    password="StrongPassword2026!",
                    role_code=role,
                ),
            )
            with self.assertRaises(PermissionDenied):
                self.backups.run_full(actor)
            with self.assertRaises(PermissionDenied):
                self.settings.set(actor, key="hack", value=True)
            with self.assertRaises(PermissionDenied):
                self.audit.list_recent(actor)

        logs = self.audit.list_recent(self.admin, limit=100)
        denials = [e for e in logs if e.action == "PERMISSION_DENIED"]
        self.assertGreaterEqual(len(denials), len(non_admin_roles) * 3)


if __name__ == "__main__":
    unittest.main()
