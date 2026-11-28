"""Phase 1 exit tests: auth, lockout, RBAC sidebar filtering, and audited denials."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.events import EventBus
from core.exceptions import ConflictError, PermissionDenied, ValidationError
from db.engine import ConnectionFactory
from db.migrator import run_migrations
from db.seed.seed_admin import DEFAULT_ADMIN_PASSWORD, DEFAULT_ADMIN_USERNAME, seed_admin
from models.enums import RoleCode
from models.user import UserCreate
from services.audit_service import AuditService
from services.auth_service import AuthService
from services.user_service import UserService
from ui.navigation import visible_nav_items


class TestPhase1ExitCriteria(unittest.TestCase):
    """End-to-end verification of Phase 1 Auth, Roles & Shell exit test."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "phase1.db"
        self.db_factory = ConnectionFactory(self.db_path)
        self.bus = EventBus()
        run_migrations(self.db_factory)
        seed_admin(self.db_factory)
        self.auth = AuthService(self.db_factory, self.bus)
        self.users = UserService(self.db_factory, self.bus)
        self.audit = AuditService(self.db_factory, self.bus)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_exit_flow_admin_creates_teacher_and_teacher_is_scoped_and_denied(self) -> None:
        # 1. Log in as seeded admin
        admin = self.auth.authenticate(DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)
        self.assertEqual(admin.role_code, RoleCode.ADMIN)
        admin_nav_keys = [item.key for item in visible_nav_items(admin)]
        self.assertIn("users", admin_nav_keys)

        # 2. Admin creates a teacher account
        teacher_created = self.users.create_user(
            admin,
            UserCreate(
                username="ravi.sharma",
                full_name="Ravi Sharma",
                password="TeachPassword2026!",
                role_code=RoleCode.TEACHER,
                must_change_password=False,
            ),
        )
        self.assertEqual(teacher_created.role_code, RoleCode.TEACHER)

        # 3. Log in as teacher and verify shorter sidebar
        teacher = self.auth.authenticate("ravi.sharma", "TeachPassword2026!")
        teacher_nav_keys = [item.key for item in visible_nav_items(teacher)]
        self.assertLess(len(teacher_nav_keys), len(admin_nav_keys))
        self.assertNotIn("users", teacher_nav_keys)

        # 4. Teacher attempts an admin action -> PermissionDenied + persisted audit row
        with self.assertRaises(PermissionDenied):
            self.users.create_user(
                teacher,
                UserCreate(
                    username="sneaky.admin",
                    full_name="Unauthorized User",
                    password="StrongPassword99!",
                    role_code=RoleCode.ADMIN,
                ),
            )

        entries = self.audit.list_recent(admin, limit=20)
        denials = [e for e in entries if e.action == "PERMISSION_DENIED" and e.user_id == teacher.id]
        self.assertEqual(len(denials), 1)
        self.assertIn("user.manage", denials[0].after_json or "")

    def test_failed_login_lockout_and_admin_unlock(self) -> None:
        admin = self.auth.authenticate(DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)
        teacher = self.users.create_user(
            admin,
            UserCreate(
                username="priya.verma",
                full_name="Priya Verma",
                password="ValidPass2026!",
                role_code=RoleCode.TEACHER,
            ),
        )
        t0 = datetime(2026, 11, 26, 9, 0, 0, tzinfo=timezone.utc)

        # 4 failed attempts -> ValidationError
        for i in range(4):
            with self.assertRaises(ValidationError):
                self.auth.authenticate("priya.verma", "WrongPass999", now=t0 + timedelta(seconds=i))

        # 5th failed attempt -> locks account for 15 minutes
        with self.assertRaises(PermissionDenied):
            self.auth.authenticate("priya.verma", "WrongPass999", now=t0 + timedelta(seconds=10))

        # Correct password still blocked while locked
        with self.assertRaises(PermissionDenied):
            self.auth.authenticate("priya.verma", "ValidPass2026!", now=t0 + timedelta(minutes=5))

        # Admin unlocks account -> login succeeds immediately
        self.auth.unlock_account(admin, teacher.id)
        authed = self.auth.authenticate(
            "priya.verma", "ValidPass2026!", now=t0 + timedelta(minutes=6)
        )
        self.assertEqual(authed.username, "priya.verma")

    def test_password_policy_and_duplicate_username_rejected(self) -> None:
        admin = self.auth.authenticate(DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD)

        with self.assertRaises(ValidationError):
            self.users.create_user(
                admin,
                UserCreate(
                    username="shortpw",
                    full_name="Short Pw",
                    password="abc12",
                    role_code=RoleCode.CLERK,
                ),
            )

        with self.assertRaises(ConflictError):
            self.users.create_user(
                admin,
                UserCreate(
                    username=DEFAULT_ADMIN_USERNAME,
                    full_name="Duplicate Admin",
                    password="AnotherStrongPass2026!",
                    role_code=RoleCode.ADMIN,
                ),
            )


if __name__ == "__main__":
    unittest.main()
