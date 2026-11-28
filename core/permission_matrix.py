"""Single source of truth mapping each RoleCode to its allowed permissions."""

from __future__ import annotations

from core.permissions import ALL_PERMISSIONS, Perm
from models.enums import RoleCode

MATRIX: dict[RoleCode, frozenset[str]] = {
    RoleCode.ADMIN: ALL_PERMISSIONS,
    RoleCode.PRINCIPAL: frozenset(
        {
            Perm.DASHBOARD_VIEW,
            Perm.SEARCH_QUICK,
            Perm.STUDENT_VIEW,
            Perm.STUDENT_CREATE,
            Perm.STUDENT_EDIT,
            Perm.STAFF_VIEW,
            Perm.STAFF_MANAGE,
            Perm.ACADEMIC_SETUP,
            Perm.ENROLLMENT_MANAGE,
            Perm.PROMOTION_RUN,
            Perm.ATTENDANCE_VIEW,
            Perm.ATTENDANCE_LOCK,
            Perm.EXAM_MANAGE,
            Perm.REPORT_CARD_GENERATE,
            Perm.FEE_VIEW,
            Perm.FEE_WAIVE,
            Perm.NOTICE_MANAGE,
            Perm.REPORT_VIEW,
            Perm.DATA_EXPORT,
            Perm.AUDIT_VIEW,
        }
    ),
    RoleCode.ACCOUNTANT: frozenset(
        {
            Perm.DASHBOARD_VIEW,
            Perm.SEARCH_QUICK,
            Perm.STUDENT_VIEW,
            Perm.FEE_STRUCTURE_MANAGE,
            Perm.FEE_VIEW,
            Perm.FEE_COLLECT,
            Perm.FEE_REFUND,
            Perm.RECEIPT_CANCEL,
            Perm.PAYROLL_RUN,
            Perm.REPORT_VIEW,
            Perm.DATA_EXPORT,
        }
    ),
    RoleCode.TEACHER: frozenset(
        {
            Perm.DASHBOARD_VIEW,
            Perm.SEARCH_QUICK,
            Perm.STUDENT_VIEW,
            Perm.ATTENDANCE_VIEW,
            Perm.ATTENDANCE_MARK,
            Perm.MARKS_ENTER,
            Perm.REPORT_CARD_GENERATE,
        }
    ),
    RoleCode.LIBRARIAN: frozenset(
        {
            Perm.DASHBOARD_VIEW,
            Perm.SEARCH_QUICK,
            Perm.STUDENT_VIEW,
            Perm.LIBRARY_MANAGE,
        }
    ),
    RoleCode.CLERK: frozenset(
        {
            Perm.DASHBOARD_VIEW,
            Perm.SEARCH_QUICK,
            Perm.STUDENT_VIEW,
            Perm.STUDENT_CREATE,
            Perm.STUDENT_EDIT,
            Perm.ENROLLMENT_MANAGE,
            Perm.ATTENDANCE_VIEW,
            Perm.NOTICE_MANAGE,
            Perm.TRANSPORT_MANAGE,
            Perm.INVENTORY_MANAGE,
        }
    ),
}
