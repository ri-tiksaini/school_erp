"""Complete JWT-authenticated JSON API router delegating 100% of business logic to existing services/."""

from __future__ import annotations

from dataclasses import asdict
from datetime import date
from pathlib import Path
import sqlite3
from typing import Any
from urllib.parse import parse_qs, urlparse

from config.defaults import APP_NAME, APP_VERSION
from core.events import EventBus
from core.exceptions import AppError, ConflictError, NotFoundError, PermissionDenied, ValidationError
from core.permissions import Perm, can
from db.engine import ConnectionFactory
from db.repositories.user_repository import UserRepository
from models.attendance import AttendanceEntry
from models.enums import RoleCode
from models.fee import FeeHeadInput
from models.staff import StaffCreate
from models.student import StudentCreate
from models.user import User, UserCreate
from security.key_manager import KeyManager
from server.api_auth import create_access_token, verify_access_token
from server.lan_db_bridge import LanDbSessionManager
from services.academic_setup_service import AcademicSetupService
from services.attendance_service import AttendanceService
from services.audit_service import AuditService
from services.auth_service import AuthService
from services.backup_service import BackupService
from services.calendar_service import CalendarService
from services.dashboard_service import DashboardService
from services.exam_service import ExamService
from services.fee_service import FeeService
from services.health_service import HealthService
from services.inventory_service import InventoryService
from services.leave_service import LeaveService
from services.library_service import LibraryService
from services.notice_service import NoticeService
from services.payment_service import PaymentService
from services.payroll_service import PayrollService
from services.report_service import ReportService
from services.settings_service import SettingsService
from services.staff_service import StaffService
from services.student_service import StudentService
from services.timetable_service import TimetableService
from services.transport_service import TransportService
from services.user_service import UserService


def _status_for_error(exc: AppError) -> int:
    if isinstance(exc, ValidationError):
        return 400
    if isinstance(exc, PermissionDenied):
        return 403
    if isinstance(exc, NotFoundError):
        return 404
    if isinstance(exc, ConflictError):
        return 409
    return 500


def _user_dict(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "role_id": user.role_id,
        "role": user.role_code.value,
        "role_code": user.role_code.value,
        "role_name": user.role_name,
        "is_active": user.is_active,
        "must_change_password": user.must_change_password,
        "failed_login_count": user.failed_login_count,
        "locked_until": user.locked_until,
        "last_login_at": user.last_login_at,
        "assigned_section_ids": list(user.assigned_section_ids),
        "permissions": sorted(
            getattr(Perm, k)
            for k in dir(Perm)
            if k.isupper() and can(user, getattr(Perm, k))
        ),
    }


class ApiRouter:
    """Framework-agnostic JSON route dispatcher shared by FastAPI and ThreadedLanHttpServer."""

    def __init__(
        self,
        db_factory: ConnectionFactory,
        *,
        files_dir: Path,
        jwt_secret: str,
        bus: EventBus | None = None,
        key_manager: KeyManager | None = None,
    ) -> None:
        self._db_factory = db_factory
        self._files_dir = Path(files_dir)
        self._backups_dir = self._files_dir.parent / "backups"
        self._jwt_secret = jwt_secret
        self._auth = AuthService(db_factory, bus)
        self._users = UserService(db_factory, bus)
        self._academics = AcademicSetupService(db_factory, bus)
        self._students = StudentService(db_factory, files_dir=self._files_dir, bus=bus, key_manager=key_manager)
        self._staff = StaffService(db_factory, files_dir=self._files_dir, bus=bus, key_manager=key_manager)
        self._attendance = AttendanceService(db_factory, bus)
        self._exams = ExamService(db_factory, bus)
        self._fees = FeeService(db_factory, bus)
        self._payments = PaymentService(db_factory, bus)
        self._timetable = TimetableService(db_factory, bus)
        self._leave = LeaveService(db_factory, bus)
        self._payroll = PayrollService(db_factory, bus)
        self._library = LibraryService(db_factory, bus)
        self._transport = TransportService(db_factory, bus)
        self._inventory = InventoryService(db_factory, bus)
        self._notices = NoticeService(db_factory, bus)
        self._calendar = CalendarService(db_factory, bus)
        self._health = HealthService(db_factory, bus=bus, key_manager=key_manager)
        self._dashboard = DashboardService(db_factory)
        self._reports = ReportService(db_factory)
        self._backups = BackupService(db_factory, files_dir=self._files_dir, backups_dir=self._backups_dir, bus=bus)
        self._audit = AuditService(db_factory, bus)
        self._settings = SettingsService(db_factory, bus)
        self._user_repo = UserRepository()
        self._lan_db = LanDbSessionManager(db_factory)

    def close(self) -> None:
        self._lan_db.close_all()

    def _resolve_actor(self, auth_header: str | None) -> User:
        if not auth_header or not auth_header.startswith("Bearer "):
            raise PermissionDenied("Authorization Bearer token required.")
        claims = verify_access_token(auth_header[7:].strip(), secret=self._jwt_secret)
        user_id = int(claims["sub"])
        conn = self._db_factory.open()
        try:
            user = self._user_repo.get_by_id(conn, user_id)
        finally:
            conn.close()
        if user is None or not user.is_active:
            raise PermissionDenied("User account is inactive or no longer exists.")
        return user

    def dispatch(
        self,
        method: str,
        raw_path: str,
        *,
        body: dict[str, Any] | None = None,
        auth_header: str | None = None,
        client_ip: str | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """Execute a JSON API call and return (http_status, json_dict)."""
        parsed = urlparse(raw_path)
        path = parsed.path.rstrip("/") or "/"
        qs = {k: v[0] for k, v in parse_qs(parsed.query).items() if v}
        payload = body or {}

        try:
            if method == "GET" and path == "/health":
                return 200, {"app": APP_NAME, "version": APP_VERSION, "status": "ok", "mode": "lan_server"}

            if method == "POST" and path == "/api/auth/login":
                user = self._auth.authenticate(
                    str(payload.get("username", "")),
                    str(payload.get("password", "")),
                    client_ip=client_ip,
                )
                token = create_access_token(user, secret=self._jwt_secret)
                return 200, {
                    "access_token": token,
                    "token_type": "bearer",
                    "user": _user_dict(user),
                }

            actor = self._resolve_actor(auth_header)

            # Current session & password rotation
            if method == "GET" and path == "/api/auth/me":
                return 200, {"user": _user_dict(actor)}
            if method == "POST" and path == "/api/auth/change-password":
                self._auth.change_password(
                    actor,
                    str(payload.get("old_password", "")),
                    str(payload.get("new_password", "")),
                )
                return 200, {"ok": True}

            # JWT-authenticated SQLite-over-LAN endpoints for PyQt6 desktop clients
            if method == "POST" and path == "/api/lan/db/open":
                return 200, {"session_id": self._lan_db.open_session(actor.id)}
            if method == "POST" and path == "/api/lan/db/exec":
                return 200, self._lan_db.execute(
                    str(payload["session_id"]), actor.id, str(payload["sql"]), payload.get("params")
                )
            if method == "POST" and path == "/api/lan/db/execmany":
                return 200, self._lan_db.executemany(
                    str(payload["session_id"]), actor.id, str(payload["sql"]), list(payload.get("params_list", []))
                )
            if method == "POST" and path == "/api/lan/db/close":
                self._lan_db.close_session(str(payload["session_id"]), actor.id)
                return 200, {"closed": True}

            # 1. Dashboard
            if method == "GET" and path == "/api/dashboard/summary":
                return 200, asdict(self._dashboard.summary(actor))

            # 2. Students
            if method == "GET" and path == "/api/students":
                rows = self._students.list_students(actor)
                return 200, {
                    "items": [
                        {
                            "id": s.id,
                            "admission_no": s.admission_no,
                            "full_name": s.full_name,
                            "first_name": s.first_name,
                            "last_name": s.last_name,
                            "dob": s.dob,
                            "gender": s.gender,
                            "admission_date": s.admission_date,
                            "status": s.status,
                        }
                        for s in rows
                    ]
                }
            if method == "POST" and path == "/api/students":
                s = self._students.create(
                    actor,
                    StudentCreate(
                        admission_no=str(payload.get("admission_no", "")),
                        first_name=str(payload.get("first_name", "")),
                        last_name=str(payload.get("last_name", "")),
                        dob=str(payload.get("dob", "2015-01-01")),
                        gender=str(payload.get("gender", "M")),
                        admission_date=str(payload.get("admission_date", date.today().isoformat())),
                    ),
                )
                return 200, {"id": s.id, "admission_no": s.admission_no, "full_name": s.full_name}
            if method == "POST" and path == "/api/students/deactivate":
                self._students.deactivate(actor, int(payload["id"]))
                return 200, {"ok": True}
            if method == "POST" and path == "/api/students/delete":
                self._students.delete(actor, int(payload["id"]))
                return 200, {"ok": True}

            # 3. Staff
            if method == "GET" and path == "/api/staff":
                rows = self._staff.list_staff(actor)
                return 200, {
                    "items": [
                        {
                            "id": s.id,
                            "employee_code": s.employee_code,
                            "full_name": s.full_name,
                            "designation": s.designation,
                            "department": s.department,
                            "phone": s.phone,
                            "email": s.email,
                            "is_active": s.is_active,
                        }
                        for s in rows
                    ]
                }
            if method == "POST" and path == "/api/staff":
                s = self._staff.create(
                    actor,
                    StaffCreate(
                        full_name=str(payload.get("full_name", "")),
                        department=str(payload.get("department", "Academics")),
                        designation=str(payload.get("designation", "Teacher")),
                        phone=str(payload.get("phone", "")),
                        email=str(payload.get("email", "")),
                        joining_date=str(payload.get("joining_date", date.today().isoformat())),
                    ),
                )
                return 200, {"id": s.id, "employee_code": s.employee_code, "full_name": s.full_name}
            if method == "POST" and path == "/api/staff/deactivate":
                self._staff.deactivate(actor, int(payload["id"]))
                return 200, {"ok": True}
            if method == "POST" and path == "/api/staff/delete":
                self._staff.delete(actor, int(payload["id"]))
                return 200, {"ok": True}

            # 4. Academics (Years, Classes, Sections, Subjects)
            if method == "GET" and path == "/api/academics":
                years = self._academics.list_academic_years()
                classes = self._academics.list_classes()
                sections = self._academics.list_sections()
                subjects = self._academics.list_subjects()
                return 200, {
                    "years": [asdict(y) for y in years],
                    "classes": [asdict(c) for c in classes],
                    "sections": [asdict(s) for s in sections],
                    "subjects": [asdict(s) for s in subjects],
                }
            if method == "POST" and path == "/api/academics/years":
                y = self._academics.create_academic_year(
                    actor,
                    name=str(payload["name"]),
                    start_date=str(payload["start_date"]),
                    end_date=str(payload["end_date"]),
                    is_current=bool(payload.get("is_current", True)),
                )
                return 200, asdict(y)
            if method == "POST" and path == "/api/academics/years/delete":
                self._academics.delete_academic_year(actor, int(payload["id"]))
                return 200, {"ok": True}
            if method == "POST" and path == "/api/academics/classes":
                c = self._academics.create_class(actor, name=str(payload["name"]), grade_order=int(payload.get("grade_order", 1)))
                return 200, asdict(c)
            if method == "POST" and path == "/api/academics/classes/delete":
                self._academics.delete_class(actor, int(payload["id"]))
                return 200, {"ok": True}
            if method == "POST" and path == "/api/academics/sections":
                s = self._academics.create_section(
                    actor, class_id=int(payload["class_id"]), name=str(payload["name"]), capacity=int(payload.get("capacity", 40))
                )
                return 200, asdict(s)
            if method == "POST" and path == "/api/academics/sections/delete":
                self._academics.delete_section(actor, int(payload["id"]))
                return 200, {"ok": True}
            if method == "POST" and path == "/api/academics/subjects":
                s = self._academics.create_subject(actor, code=str(payload["code"]), name=str(payload["name"]))
                return 200, asdict(s)
            if method == "POST" and path == "/api/academics/subjects/delete":
                self._academics.delete_subject(actor, int(payload["id"]))
                return 200, {"ok": True}

            # 5. Timetable
            if method == "GET" and path == "/api/timetable":
                sec_id = int(qs.get("section_id", "0"))
                slots = self._timetable.section_timetable(actor, sec_id) if sec_id else []
                return 200, {"items": [asdict(s) for s in slots]}
            if method == "POST" and path == "/api/timetable/assign":
                slot = self._timetable.assign_slot(
                    actor,
                    section_id=int(payload["section_id"]),
                    day_of_week=int(payload["day_of_week"]),
                    period_no=int(payload["period_no"]),
                    subject_id=int(payload["subject_id"]),
                    teacher_id=int(payload["teacher_id"]) if payload.get("teacher_id") else None,
                    room=str(payload.get("room", "")),
                )
                return 200, asdict(slot)
            if method == "POST" and path == "/api/timetable/remove":
                self._timetable.remove_slot(actor, int(payload["id"]))
                return 200, {"ok": True}

            # 6. Attendance
            if method == "GET" and path == "/api/attendance/sheet":
                ay = self._academics.get_current_year()
                if ay is None:
                    return 200, {"items": [], "locked": False}
                sec_id = int(qs.get("section_id", "0"))
                att_date = qs.get("date", date.today().isoformat())
                if not sec_id:
                    return 200, {"items": [], "locked": False}
                sheet = self._attendance.sheet_for(actor, academic_year_id=ay.id, section_id=sec_id, att_date=att_date)
                return 200, {"items": [asdict(r) for r in sheet.rows], "locked": sheet.is_locked, "academic_year_id": ay.id}
            if method == "POST" and path == "/api/attendance/mark":
                entries = [
                    AttendanceEntry(
                        student_id=int(e["student_id"]),
                        status=str(e["status"]),
                        remarks=str(e.get("remarks", "")),
                    )
                    for e in payload.get("entries", [])
                ]
                saved = self._attendance.mark_bulk(
                    actor,
                    academic_year_id=int(payload["academic_year_id"]),
                    section_id=int(payload["section_id"]),
                    att_date=str(payload["att_date"]),
                    entries=entries,
                )
                return 200, {"saved": saved}
            if method == "POST" and path == "/api/attendance/lock":
                self._attendance.lock_day(
                    actor, section_id=int(payload["section_id"]), att_date=str(payload["att_date"])
                )
                return 200, {"ok": True}

            # 7. Exams
            if method == "GET" and path == "/api/exams":
                ay = self._academics.get_current_year()
                exams = self._exams.list_exams(ay.id) if ay else []
                return 200, {"items": [asdict(e) for e in exams], "academic_year_id": ay.id if ay else None}
            if method == "POST" and path == "/api/exams":
                ay = self._academics.get_current_year()
                if ay is None:
                    raise ValidationError("Create an academic year first.")
                ex = self._exams.create_exam(
                    actor, academic_year_id=ay.id, name=str(payload["name"]), term=str(payload.get("term", "Term 1"))
                )
                return 200, asdict(ex)
            if method == "POST" and path == "/api/exams/delete":
                self._exams.delete_exam(actor, int(payload["id"]))
                return 200, {"ok": True}

            # 8. Fees & Payments
            if method == "GET" and path == "/api/fees":
                ay = self._academics.get_current_year()
                structs = self._fees.list_structures(ay.id) if ay else []
                defaulters = self._fees.defaulters_report(actor, academic_year_id=ay.id) if ay else []
                day_book = self._payments.day_book(actor, pay_date=qs.get("date", date.today().isoformat()))
                return 200, {
                    "academic_year_id": ay.id if ay else None,
                    "structures": [
                        {"id": s.id, "name": s.name, "heads_count": len(s.heads), "total_paise": s.total_paise}
                        for s in structs
                    ],
                    "defaulters": [asdict(d) for d in defaulters],
                    "day_book": [asdict(p) for p in day_book],
                }
            if method == "POST" and path == "/api/fees/structures":
                ay = self._academics.get_current_year()
                if ay is None:
                    raise ValidationError("Create an academic year first.")
                fs = self._fees.build_structure(
                    actor,
                    academic_year_id=ay.id,
                    class_id=int(payload["class_id"]),
                    name=str(payload["name"]),
                    components=[
                        FeeHeadInput(
                            head_name=str(payload.get("head_name", "Tuition Fee")),
                            amount_paise=int(payload["amount_paise"]),
                            due_date=str(payload.get("due_date", ay.start_date)),
                        )
                    ],
                )
                return 200, {"id": fs.id, "name": fs.name, "total_paise": fs.total_paise}
            if method == "POST" and path == "/api/fees/structures/delete":
                self._fees.delete_structure(actor, int(payload["id"]))
                return 200, {"ok": True}
            if method == "POST" and path == "/api/fees/assign":
                self._fees.assign_to_student(
                    actor, student_id=int(payload["student_id"]), structure_id=int(payload["structure_id"])
                )
                return 200, {"ok": True}
            if method == "POST" and path == "/api/payments/collect":
                ay = self._academics.get_current_year()
                ay_id = int(payload.get("academic_year_id") or (ay.id if ay else 0))
                receipt = self._payments.collect(
                    actor,
                    student_id=int(payload["student_id"]),
                    academic_year_id=ay_id,
                    amount_paise=int(payload["amount_paise"]),
                    mode=str(payload.get("mode", "CASH")),
                    reference_no=str(payload.get("reference_no", "")),
                    fiscal_year=str(payload.get("fiscal_year", "2026-27")),
                )
                return 200, {
                    "id": receipt.id,
                    "receipt_no": receipt.receipt_no,
                    "amount_paise": receipt.amount_paise,
                    "mode": receipt.mode,
                }
            if method == "POST" and path == "/api/payments/cancel":
                rev = self._payments.cancel_receipt(
                    actor, receipt_no=str(payload["receipt_no"]), reason=str(payload["reason"])
                )
                return 200, {"id": rev.id, "receipt_no": rev.receipt_no}

            # 9. Leave & Payroll
            if method == "GET" and path == "/api/leaves":
                return 200, {"items": [asdict(r) for r in self._leave.list_requests(actor)]}
            if method == "POST" and path == "/api/leaves":
                lid = self._leave.apply_leave(
                    actor,
                    staff_id=int(payload["staff_id"]),
                    leave_type=str(payload["leave_type"]),
                    start_date=str(payload["start_date"]),
                    end_date=str(payload["end_date"]),
                    reason=str(payload.get("reason", "")),
                )
                return 200, {"id": lid}
            if method == "POST" and path == "/api/leaves/decide":
                self._leave.decide_leave(actor, request_id=int(payload["id"]), approve=bool(payload["approve"]))
                return 200, {"ok": True}
            if method == "POST" and path == "/api/leaves/delete":
                self._leave.delete_request(actor, int(payload["id"]))
                return 200, {"ok": True}
            if method == "GET" and path == "/api/payroll":
                ym = qs.get("month", date.today().strftime("%Y-%m"))
                return 200, {"items": [asdict(p) for p in self._payroll.list_payslips(actor, ym)]}
            if method == "POST" and path == "/api/payroll/run":
                slips = self._payroll.run_month(actor, year_month=str(payload["month"]))
                return 200, {"count": len(slips)}

            # 10. Library
            if method == "GET" and path == "/api/library":
                return 200, {
                    "books": [asdict(b) for b in self._library.list_books(actor)],
                    "loans": [asdict(l) for l in self._library.list_loans(actor)],
                }
            if method == "POST" and path == "/api/library/books":
                b = self._library.add_book(
                    actor,
                    isbn=str(payload.get("isbn", "")),
                    title=str(payload["title"]),
                    author=str(payload.get("author", "")),
                    total_copies=int(payload.get("total_copies", 1)),
                )
                return 200, asdict(b)
            if method == "POST" and path == "/api/library/books/delete":
                self._library.delete_book(actor, int(payload["id"]))
                return 200, {"ok": True}
            if method == "POST" and path == "/api/library/issue":
                loan = self._library.issue_book(actor, book_id=int(payload["book_id"]), student_id=int(payload["student_id"]))
                return 200, asdict(loan)
            if method == "POST" and path == "/api/library/return":
                loan = self._library.return_book(actor, loan_id=int(payload["loan_id"]))
                return 200, asdict(loan)

            # 11. Transport
            if method == "GET" and path == "/api/transport":
                return 200, {"items": [asdict(r) for r in self._transport.list_routes(actor)]}
            if method == "POST" and path == "/api/transport/routes":
                r = self._transport.create_route(
                    actor,
                    route_code=str(payload.get("route_code") or str(payload["name"])[:10].upper().replace(" ", "-")),
                    name=str(payload["name"]),
                    vehicle_no=str(payload.get("vehicle_no", "")),
                    driver_name=str(payload.get("driver_name", "")),
                    capacity=int(payload.get("capacity", 40)),
                )
                return 200, asdict(r)
            if method == "POST" and path == "/api/transport/routes/delete":
                self._transport.delete_route(actor, int(payload["id"]))
                return 200, {"ok": True}
            if method == "POST" and path == "/api/transport/assign":
                ay = self._academics.get_current_year()
                if ay is None:
                    raise ValidationError("Create an academic year first.")
                aid = self._transport.assign_student(
                    actor, academic_year_id=ay.id, student_id=int(payload["student_id"]), route_id=int(payload["route_id"])
                )
                return 200, {"id": aid}

            # 12. Inventory
            if method == "GET" and path == "/api/inventory":
                return 200, {"items": [asdict(i) for i in self._inventory.list_items(actor)]}
            if method == "POST" and path == "/api/inventory/items":
                it = self._inventory.add_item(
                    actor,
                    item_code=str(payload["item_code"]),
                    name=str(payload["name"]),
                    quantity=int(payload.get("quantity", 0)),
                    min_stock=int(payload.get("min_stock", 5)),
                )
                return 200, asdict(it)
            if method == "POST" and path == "/api/inventory/adjust":
                it = self._inventory.adjust_stock(
                    actor, item_id=int(payload["id"]), delta_qty=int(payload["delta_qty"]), reason=str(payload.get("reason", "Adjustment"))
                )
                return 200, asdict(it)
            if method == "POST" and path == "/api/inventory/items/delete":
                self._inventory.delete_item(actor, int(payload["id"]))
                return 200, {"ok": True}

            # 13. Notices, Calendar & Health
            if method == "GET" and path == "/api/notices":
                return 200, {"items": [asdict(n) for n in self._notices.list_notices(actor)]}
            if method == "POST" and path == "/api/notices":
                nid = self._notices.publish(
                    actor, title=str(payload["title"]), body=str(payload["body"]), audience=str(payload.get("audience", "ALL"))
                )
                return 200, {"id": nid}
            if method == "POST" and path == "/api/notices/delete":
                self._notices.delete_notice(actor, int(payload["id"]))
                return 200, {"ok": True}
            if method == "GET" and path == "/api/calendar":
                ay = self._academics.get_current_year()
                evs = self._calendar.list_events(actor, ay.id) if ay else []
                return 200, {"items": [asdict(e) for e in evs]}
            if method == "POST" and path == "/api/calendar":
                ay = self._academics.get_current_year()
                if ay is None:
                    raise ValidationError("Create an academic year first.")
                eid = self._calendar.add_event(
                    actor,
                    academic_year_id=ay.id,
                    title=str(payload["title"]),
                    event_type=str(payload.get("event_type", "EVENT")),
                    start_date=str(payload["start_date"]),
                )
                return 200, {"id": eid}
            if method == "POST" and path == "/api/calendar/delete":
                self._calendar.delete_event(actor, int(payload["id"]))
                return 200, {"ok": True}
            if method == "GET" and path == "/api/health-records":
                return 200, {"items": self._health.list_all(actor)}
            if method == "POST" and path == "/api/health-records":
                hid = self._health.add_record(
                    actor,
                    student_id=int(payload["student_id"]),
                    record_type=str(payload["record_type"]),
                    summary=str(payload["summary"]),
                )
                return 200, {"id": hid}
            if method == "POST" and path == "/api/health-records/delete":
                self._health.delete_record(actor, int(payload["id"]))
                return 200, {"ok": True}

            # 14. Reports, Backups, Audit, Users, Settings
            if method == "GET" and path == "/api/reports":
                key = qs.get("key")
                if key:
                    ay = self._academics.get_current_year()
                    result = self._reports.run_report(actor, key, academic_year_id=ay.id if ay else None)
                    return 200, {"key": key, "columns": list(result.columns), "rows": [[r.get(col, "") for col in result.columns] for r in result.rows]}
                return 200, {"reports": [{"key": k, "title": title} for k, title in self._reports.list_reports()]}
            if method == "GET" and path == "/api/backups":
                files = self._backups.list_backups()
                return 200, {"items": [{"filename": p.name, "size_kb": round(p.stat().st_size / 1024, 1)} for p in files]}
            if method == "POST" and path == "/api/backups/create":
                meta = self._backups.run_full(actor)
                return 200, {"filename": meta.path.name, "sha256": meta.sha256}
            if method == "POST" and path == "/api/backups/delete":
                self._backups.delete_backup(actor, str(payload["filename"]))
                return 200, {"ok": True}
            if method == "GET" and path == "/api/audit":
                rows = self._audit.list_recent(actor, limit=100)
                return 200, {"items": [asdict(r) for r in rows]}
            if method == "GET" and path == "/api/users":
                users = self._users.list_users(actor)
                roles = self._users.list_roles()
                return 200, {
                    "users": [_user_dict(u) for u in users],
                    "roles": [{"code": r.code.value, "name": r.name} for r in roles],
                }
            if method == "POST" and path == "/api/users":
                u = self._users.create_user(
                    actor,
                    UserCreate(
                        username=str(payload["username"]),
                        full_name=str(payload["full_name"]),
                        password=str(payload["password"]),
                        role_code=RoleCode(str(payload["role_code"])),
                        must_change_password=bool(payload.get("must_change_password", False)),
                    ),
                )
                return 200, _user_dict(u)
            if method == "POST" and path == "/api/users/toggle":
                self._users.set_active(actor, int(payload["id"]), bool(payload["is_active"]))
                return 200, {"ok": True}
            if method == "POST" and path == "/api/users/unlock":
                self._auth.unlock_account(actor, int(payload["id"]))
                return 200, {"ok": True}
            if method == "POST" and path == "/api/users/delete":
                self._users.delete_user(actor, int(payload["id"]))
                return 200, {"ok": True}
            if method == "GET" and path == "/api/settings":
                return 200, {"settings": self._settings.get_all()}
            if method == "POST" and path == "/api/settings":
                for k, v in payload.items():
                    self._settings.set(actor, key=str(k), value=v)
                return 200, {"ok": True}

            return 404, {"error": f"Unknown route: {method} {path}"}
        except AppError as exc:
            return _status_for_error(exc), {"error": exc.message}
        except sqlite3.IntegrityError as exc:
            return 409, {"error": str(exc), "sqlite_error": "IntegrityError"}
        except sqlite3.OperationalError as exc:
            return 500, {"error": str(exc), "sqlite_error": "OperationalError"}
        except KeyError as exc:
            return 400, {"error": f"Missing required field: {exc}"}
        except Exception as exc:
            return 500, {"error": str(exc)}
