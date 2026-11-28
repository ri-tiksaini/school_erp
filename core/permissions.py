"""Permission constants, RBAC guards, and parameterized row-level scoping."""

from __future__ import annotations

from typing import TYPE_CHECKING

from core.exceptions import PermissionDenied
from models.enums import RoleCode

if TYPE_CHECKING:
    from models.user import User


class Perm:
    """Canonical permission string constants referenced by services and navigation."""

    # Dashboard & Lookup
    DASHBOARD_VIEW = "dashboard.view"
    SEARCH_QUICK = "search.quick"

    # People
    STUDENT_VIEW = "student.view"
    STUDENT_CREATE = "student.create"
    STUDENT_EDIT = "student.edit"
    STUDENT_DEACTIVATE = "student.deactivate"
    STAFF_VIEW = "staff.view"
    STAFF_MANAGE = "staff.manage"

    # Academics & Attendance
    ACADEMIC_SETUP = "academic.setup"
    ENROLLMENT_MANAGE = "enrollment.manage"
    PROMOTION_RUN = "promotion.run"
    ATTENDANCE_VIEW = "attendance.view"
    ATTENDANCE_MARK = "attendance.mark"
    ATTENDANCE_LOCK = "attendance.lock"

    # Exams & Grades
    EXAM_MANAGE = "exam.manage"
    MARKS_ENTER = "marks.enter"
    REPORT_CARD_GENERATE = "report_card.generate"

    # Fees & Finance
    FEE_STRUCTURE_MANAGE = "fee.structure_manage"
    FEE_VIEW = "fee.view"
    FEE_COLLECT = "fee.collect"
    FEE_WAIVE = "fee.waive"
    FEE_REFUND = "fee.refund"
    RECEIPT_CANCEL = "receipt.cancel"
    PAYROLL_RUN = "payroll.run"

    # Operations
    LIBRARY_MANAGE = "library.manage"
    TRANSPORT_MANAGE = "transport.manage"
    INVENTORY_MANAGE = "inventory.manage"
    NOTICE_MANAGE = "notice.manage"
    REPORT_VIEW = "report.view"
    DATA_EXPORT = "data.export"
    DATA_IMPORT = "data.import"

    # Administration & Security
    USER_MANAGE = "user.manage"
    AUDIT_VIEW = "audit.view"
    BACKUP_RUN = "backup.run"
    SETTINGS_MANAGE = "settings.manage"


ALL_PERMISSIONS: frozenset[str] = frozenset(
    value
    for name, value in vars(Perm).items()
    if not name.startswith("_") and isinstance(value, str)
)


def can(user: User | None, perm: str) -> bool:
    """Return True if an active user's role grants the requested permission."""
    from core.permission_matrix import MATRIX

    if user is None or not user.is_active:
        return False
    return perm in MATRIX.get(user.role_code, frozenset())


def require(user: User | None, perm: str) -> None:
    """Enforce RBAC inside service methods by raising PermissionDenied on failure."""
    if not can(user, perm):
        actor = user.username if user is not None else "anonymous"
        raise PermissionDenied(
            f"User '{actor}' does not have permission '{perm}'.",
            details={"actor": actor, "permission": perm},
        )


def scope_filter(user: User, alias: str = "e") -> tuple[str, list[int]]:
    """Build a parameterized SQL WHERE clause restricting teachers to their assigned sections."""
    if user.role_code != RoleCode.TEACHER:
        return "1 = 1", []

    if not user.assigned_section_ids:
        return "1 = 0", []

    if not alias.replace("_", "").isalnum():
        raise ValueError(f"Invalid SQL table alias: {alias!r}")

    placeholders = ", ".join("?" for _ in user.assigned_section_ids)
    return f"{alias}.section_id IN ({placeholders})", list(user.assigned_section_ids)
