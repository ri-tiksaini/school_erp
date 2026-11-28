"""Unit tests for RBAC permission matrix, guards, and parameterized row-level scoping."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.exceptions import PermissionDenied
from core.permissions import Perm, can, require, scope_filter
from core.session import Session
from models.enums import RoleCode
from models.user import User


def _make_user(
    role_code: RoleCode,
    *,
    is_active: bool = True,
    sections: tuple[int, ...] = (),
) -> User:
    return User(
        id=1,
        username=role_code.value.lower(),
        full_name=role_code.value.title(),
        role_id=1,
        role_code=role_code,
        role_name=role_code.value.title(),
        is_active=is_active,
        assigned_section_ids=sections,
    )


class TestPermissionsAndSession(unittest.TestCase):
    """Verify RBAC matrix rules, teacher section scoping, and session idle timeout."""

    def test_admin_has_user_manage_and_teacher_does_not(self) -> None:
        admin = _make_user(RoleCode.ADMIN)
        teacher = _make_user(RoleCode.TEACHER, sections=(10, 11))

        self.assertTrue(can(admin, Perm.USER_MANAGE))
        self.assertTrue(can(teacher, Perm.ATTENDANCE_MARK))
        self.assertFalse(can(teacher, Perm.USER_MANAGE))

        with self.assertRaises(PermissionDenied):
            require(teacher, Perm.USER_MANAGE)

    def test_inactive_user_has_no_permissions(self) -> None:
        inactive_admin = _make_user(RoleCode.ADMIN, is_active=False)
        self.assertFalse(can(inactive_admin, Perm.USER_MANAGE))
        self.assertFalse(can(None, Perm.DASHBOARD_VIEW))

    def test_scope_filter_parameterizes_teacher_sections(self) -> None:
        admin = _make_user(RoleCode.ADMIN)
        self.assertEqual(scope_filter(admin, alias="enr"), ("1 = 1", []))

        unassigned_teacher = _make_user(RoleCode.TEACHER, sections=())
        self.assertEqual(scope_filter(unassigned_teacher, alias="enr"), ("1 = 0", []))

        teacher = _make_user(RoleCode.TEACHER, sections=(4, 7))
        sql, params = scope_filter(teacher, alias="enr")
        self.assertEqual(sql, "enr.section_id IN (?, ?)")
        self.assertEqual(params, [4, 7])

    def test_session_idle_timeout(self) -> None:
        session = Session(idle_timeout_minutes=30)
        admin = _make_user(RoleCode.ADMIN)
        t0 = datetime(2026, 11, 26, 10, 0, 0, tzinfo=timezone.utc)

        session.set_user(admin)
        session.touch(now=t0)
        self.assertFalse(session.is_expired(now=t0 + timedelta(minutes=29)))
        self.assertTrue(session.is_expired(now=t0 + timedelta(minutes=30)))


if __name__ == "__main__":
    unittest.main()
