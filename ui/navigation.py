"""Permission-filtered sidebar registry mapping modules to view factories."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from core.context import AppContext
from core.permissions import Perm, can
from models.user import User


@dataclass(frozen=True, slots=True)
class NavItem:
    key: str
    label: str
    required_perm: str | None
    view_factory: Callable[[AppContext], Any]


def _lazy(module_path: str, class_name: str) -> Callable[[AppContext], Any]:
    def _factory(ctx: AppContext) -> Any:
        mod = __import__(module_path, fromlist=[class_name])
        return getattr(mod, class_name)(ctx)
    return _factory


NAV_REGISTRY: tuple[NavItem, ...] = (
    NavItem("dashboard", "Dashboard", Perm.DASHBOARD_VIEW, _lazy("ui.views.dashboard_view", "DashboardView")),
    NavItem("students", "Students", Perm.STUDENT_VIEW, _lazy("ui.views.student_list_view", "StudentListView")),
    NavItem("staff", "Staff", Perm.STAFF_VIEW, _lazy("ui.views.staff_list_view", "StaffListView")),
    NavItem("import", "Bulk Import", Perm.DATA_IMPORT, _lazy("ui.views.import_view", "ImportView")),
    NavItem("classes", "Classes & Sections", Perm.ACADEMIC_SETUP, _lazy("ui.views.class_setup_view", "ClassSetupView")),
    NavItem("subjects", "Subjects", Perm.ACADEMIC_SETUP, _lazy("ui.views.subject_setup_view", "SubjectSetupView")),
    NavItem("promotion", "Promotion & Alumni", Perm.PROMOTION_RUN, _lazy("ui.views.promotion_view", "PromotionView")),
    NavItem("timetable", "Timetable", Perm.DASHBOARD_VIEW, _lazy("ui.views.timetable_view", "TimetableView")),
    NavItem("attendance_mark", "Mark Attendance", Perm.ATTENDANCE_MARK, _lazy("ui.views.attendance_mark_view", "AttendanceMarkView")),
    NavItem("attendance_report", "Attendance Reports", Perm.ATTENDANCE_VIEW, _lazy("ui.views.attendance_report_view", "AttendanceReportView")),
    NavItem("exams", "Exams", Perm.EXAM_MANAGE, _lazy("ui.views.exam_list_view", "ExamListView")),
    NavItem("marks_entry", "Marks Entry", Perm.MARKS_ENTER, _lazy("ui.views.marks_entry_view", "MarksEntryView")),
    NavItem("report_cards", "Report Cards", Perm.REPORT_CARD_GENERATE, _lazy("ui.views.report_card_view", "ReportCardView")),
    NavItem("fee_structures", "Fee Structures", Perm.FEE_STRUCTURE_MANAGE, _lazy("ui.views.fee_structure_view", "FeeStructureView")),
    NavItem("fee_collect", "Collect Fees", Perm.FEE_COLLECT, _lazy("ui.views.fee_collect_view", "FeeCollectView")),
    NavItem("fee_due", "Fee Dues & Day Book", Perm.FEE_VIEW, _lazy("ui.views.fee_due_view", "FeeDueView")),
    NavItem("leave", "Staff Leave", Perm.STAFF_VIEW, _lazy("ui.views.leave_view", "LeaveView")),
    NavItem("payroll", "Payroll", Perm.PAYROLL_RUN, _lazy("ui.views.payroll_view", "PayrollView")),
    NavItem("library_catalog", "Library Catalog", Perm.LIBRARY_MANAGE, _lazy("ui.views.library_catalog_view", "LibraryCatalogView")),
    NavItem("library_circulation", "Library Circulation", Perm.LIBRARY_MANAGE, _lazy("ui.views.library_circulation_view", "LibraryCirculationView")),
    NavItem("transport", "Transport", Perm.TRANSPORT_MANAGE, _lazy("ui.views.transport_view", "TransportView")),
    NavItem("inventory", "Inventory", Perm.INVENTORY_MANAGE, _lazy("ui.views.inventory_view", "InventoryView")),
    NavItem("notices", "Notices & Outbox", Perm.DASHBOARD_VIEW, _lazy("ui.views.notice_view", "NoticeView")),
    NavItem("calendar", "Academic Calendar", Perm.DASHBOARD_VIEW, _lazy("ui.views.calendar_view", "CalendarView")),
    NavItem("health", "Health & Incidents", Perm.STUDENT_VIEW, _lazy("ui.views.health_view", "HealthView")),
    NavItem("reports", "Reports & Exports", Perm.REPORT_VIEW, _lazy("ui.views.reports_view", "ReportsView")),
    NavItem("backups", "Backup & Restore", Perm.BACKUP_RUN, _lazy("ui.views.backup_view", "BackupView")),
    NavItem("audit_log", "Audit Log", Perm.AUDIT_VIEW, _lazy("ui.views.audit_log_view", "AuditLogView")),
    NavItem("settings", "Settings", Perm.SETTINGS_MANAGE, _lazy("ui.views.settings_view", "SettingsView")),
    NavItem("users", "User Management", Perm.USER_MANAGE, _lazy("ui.views.user_management_view", "UserManagementView")),
)


def visible_nav_items(user: User | None) -> list[NavItem]:
    """Return only sidebar items the current user is permitted to access."""
    return [
        item
        for item in NAV_REGISTRY
        if item.required_perm is None or can(user, item.required_perm)
    ]
