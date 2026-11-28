"""RBAC-enforced attendance marking, locking, defaulter math, and monthly grid service."""

from __future__ import annotations

import calendar
from collections import defaultdict
from collections.abc import Sequence
from datetime import date

from core.events import EventBus
from core.exceptions import PermissionDenied, ValidationError
from core.permissions import Perm, can, require
from db.engine import ConnectionFactory
from db.repositories.attendance_repository import AttendanceRepository
from db.repositories.enrollment_repository import EnrollmentRepository
from db.transaction import transaction
from models.attendance import (
    AttendanceDefaulter,
    AttendanceEntry,
    AttendanceSheet,
    AttendanceSheetRow,
    MonthlyAttendanceGrid,
    MonthlyGridRow,
)
from models.user import User
from security.input_sanitizer import sanitize_text
from services.audit_service import AuditService
from utils.validators import validate_iso_date

_VALID_STATUSES = {"P", "A", "L", "E"}


def _parse_month(month: str) -> tuple[int, int, int]:
    cleaned = month.strip()
    if len(cleaned) != 7 or cleaned[4] != "-":
        raise ValidationError("Month must be in YYYY-MM format.", field="month")
    try:
        year = int(cleaned[:4])
        mon = int(cleaned[5:7])
        _, days = calendar.monthrange(year, mon)
    except Exception as exc:
        raise ValidationError(f"Invalid month: {month!r}", field="month") from exc
    return year, mon, days


class AttendanceService:
    """Manages daily & period attendance, day locks, holiday validation, and monthly reporting."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._att = AttendanceRepository()
        self._enrollments = EnrollmentRepository()
        self._audit = AuditService(db_factory, bus)

    def _guard(self, actor: User | None, perm: str, entity_id: str = "*") -> User:
        try:
            require(actor, perm)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor, permission=perm, entity_type="attendance", entity_id=entity_id
            )
            raise
        assert actor is not None
        return actor

    def add_holiday(self, actor: User | None, *, holiday_date: str, title: str) -> None:
        """Configure a school holiday that blocks attendance marking."""
        authed = self._guard(actor, Perm.ACADEMIC_SETUP, entity_id=holiday_date)
        clean_date = validate_iso_date(holiday_date, field="holiday_date", required=True)
        assert clean_date is not None
        clean_title = sanitize_text(title, max_length=120)
        if not clean_title:
            raise ValidationError("Holiday title is required.", field="title")
        with transaction(self._db_factory, self._bus) as tx:
            self._att.add_holiday(tx.conn, holiday_date=clean_date, title=clean_title)
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="HOLIDAY_ADDED",
                entity_type="school_holiday",
                entity_id=clean_date,
                after={"title": clean_title},
            )

    def sheet_for(
        self,
        actor: User | None,
        *,
        academic_year_id: int,
        section_id: int,
        att_date: str,
        period_no: int = 0,
    ) -> AttendanceSheet:
        """Return section roster pre-filled with any existing attendance marks for att_date."""
        self._guard(actor, Perm.ATTENDANCE_VIEW, entity_id=f"{section_id}:{att_date}")
        clean_date = validate_iso_date(att_date, field="att_date", required=True)
        assert clean_date is not None

        conn = self._db_factory.open()
        try:
            roster = self._enrollments.roster_for_section(
                conn, academic_year_id=academic_year_id, section_id=section_id
            )
            existing = self._att.get_marks_for_section_date(
                conn, section_id=section_id, att_date=clean_date, period_no=period_no
            )
            is_locked = self._att.is_day_locked(conn, clean_date)
        finally:
            conn.close()

        label = roster[0].section_label if roster else f"Section {section_id}"
        rows = tuple(
            AttendanceSheetRow(
                student_id=r.student_id,
                admission_no=r.admission_no,
                full_name=r.full_name,
                roll_no=r.roll_no,
                status=existing.get(r.student_id, ("P", ""))[0],
                remarks=existing.get(r.student_id, ("P", ""))[1],
            )
            for r in roster
        )
        return AttendanceSheet(
            academic_year_id=academic_year_id,
            section_id=section_id,
            section_label=label,
            att_date=clean_date,
            period_no=period_no,
            is_locked=is_locked,
            rows=rows,
        )

    def mark_bulk(
        self,
        actor: User | None,
        *,
        academic_year_id: int,
        section_id: int,
        att_date: str,
        entries: Sequence[AttendanceEntry],
        period_no: int = 0,
        reason: str | None = None,
        today: date | None = None,
    ) -> int:
        """Upsert a section's attendance in one transaction, rejecting future dates, holidays, and locked days."""
        authed = self._guard(actor, Perm.ATTENDANCE_MARK, entity_id=f"{section_id}:{att_date}")
        clean_date = validate_iso_date(att_date, field="att_date", required=True)
        assert clean_date is not None

        ref_today = today or date.today()
        if date.fromisoformat(clean_date) > ref_today:
            raise ValidationError("Cannot mark attendance for a future date.", field="att_date")

        if not entries:
            raise ValidationError("At least one attendance entry is required.", field="entries")

        validated: list[tuple[int, str, str]] = []
        for entry in entries:
            st = entry.status.strip().upper()
            if st not in _VALID_STATUSES:
                raise ValidationError(
                    f"Invalid attendance status {entry.status!r}; expected P, A, L, or E."
                )
            validated.append((entry.student_id, st, sanitize_text(entry.remarks, max_length=120)))

        with transaction(self._db_factory, self._bus) as tx:
            holiday_title = self._att.is_holiday(tx.conn, clean_date)
            if holiday_title is not None:
                raise ValidationError(
                    f"Cannot mark attendance on holiday '{holiday_title}' ({clean_date}).",
                    field="att_date",
                )

            if self._att.is_day_locked(tx.conn, clean_date):
                if not can(authed, Perm.ATTENDANCE_LOCK):
                    raise PermissionDenied(
                        f"Attendance for {clean_date} is locked. Admin override required."
                    )
                clean_reason = sanitize_text(reason or "", max_length=200)
                if len(clean_reason) < 3:
                    raise ValidationError(
                        "Editing a locked attendance date requires an audited reason.",
                        field="reason",
                    )
            else:
                clean_reason = sanitize_text(reason or "", max_length=200) or None

            count = self._att.upsert_bulk(
                tx.conn,
                academic_year_id=academic_year_id,
                section_id=section_id,
                att_date=clean_date,
                period_no=period_no,
                marked_by_user_id=authed.id,
                entries=validated,
            )
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="ATTENDANCE_MARKED",
                entity_type="attendance",
                entity_id=f"{section_id}:{clean_date}:p{period_no}",
                after={"count": count, "period_no": period_no},
                reason=clean_reason,
            )
            tx.after_commit(
                "attendance.marked",
                section_id=section_id,
                att_date=clean_date,
                count=count,
            )
            return count

    def mark_period_wise(
        self,
        actor: User | None,
        *,
        academic_year_id: int,
        section_id: int,
        att_date: str,
        period_no: int,
        entries: Sequence[AttendanceEntry],
        today: date | None = None,
    ) -> int:
        """Record subject/period-wise attendance for period_no >= 1."""
        if period_no < 1:
            raise ValidationError("Period number must be >= 1.", field="period_no")
        return self.mark_bulk(
            actor,
            academic_year_id=academic_year_id,
            section_id=section_id,
            att_date=att_date,
            entries=entries,
            period_no=period_no,
            today=today,
        )

    def lock_day(self, actor: User | None, att_date: str) -> None:
        """Lock an attendance date so regular teachers cannot alter past records."""
        authed = self._guard(actor, Perm.ATTENDANCE_LOCK, entity_id=att_date)
        clean_date = validate_iso_date(att_date, field="att_date", required=True)
        assert clean_date is not None
        with transaction(self._db_factory, self._bus) as tx:
            self._att.lock_day(tx.conn, att_date=clean_date, user_id=authed.id)
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="ATTENDANCE_DAY_LOCKED",
                entity_type="attendance_lock",
                entity_id=clean_date,
            )

    def percentage(
        self,
        actor: User | None,
        *,
        student_id: int,
        start_date: str,
        end_date: str,
    ) -> float:
        """Calculate attendance percentage (P + L counted as attended) over a date range."""
        self._guard(actor, Perm.ATTENDANCE_VIEW, entity_id=str(student_id))
        s_date = validate_iso_date(start_date, field="start_date", required=True)
        e_date = validate_iso_date(end_date, field="end_date", required=True)
        assert s_date is not None and e_date is not None
        conn = self._db_factory.open()
        try:
            attended, total = self._att.student_counts_in_range(
                conn, student_id=student_id, start_date=s_date, end_date=e_date
            )
        finally:
            conn.close()
        return round((attended / total) * 100.0, 2) if total > 0 else 0.0

    def monthly_grid(
        self,
        actor: User | None,
        *,
        academic_year_id: int,
        section_id: int,
        month: str,
    ) -> MonthlyAttendanceGrid:
        """Build a students x days monthly attendance matrix for reporting and PDF export."""
        self._guard(actor, Perm.ATTENDANCE_VIEW, entity_id=f"{section_id}:{month}")
        _year, _mon, days_in_month = _parse_month(month)

        conn = self._db_factory.open()
        try:
            roster = self._enrollments.roster_for_section(
                conn, academic_year_id=academic_year_id, section_id=section_id
            )
            raw_records = self._att.section_month_records(
                conn, section_id=section_id, month_prefix=month
            )
        finally:
            conn.close()

        by_student: dict[int, dict[int, str]] = defaultdict(dict)
        for rec in raw_records:
            day_num = int(str(rec["att_date"])[8:10])
            by_student[int(rec["student_id"])][day_num] = str(rec["status"])

        grid_rows: list[MonthlyGridRow] = []
        for student in roster:
            day_map = by_student.get(student.student_id, {})
            total = len(day_map)
            attended = sum(1 for st in day_map.values() if st in ("P", "L"))
            pct = round((attended / total) * 100.0, 2) if total > 0 else 0.0
            grid_rows.append(
                MonthlyGridRow(
                    student_id=student.student_id,
                    admission_no=student.admission_no,
                    full_name=student.full_name,
                    roll_no=student.roll_no,
                    days=dict(day_map),
                    attended_days=attended,
                    total_days=total,
                    percentage=pct,
                )
            )

        label = roster[0].section_label if roster else f"Section {section_id}"
        return MonthlyAttendanceGrid(
            academic_year_id=academic_year_id,
            section_id=section_id,
            section_label=label,
            month=month,
            days_in_month=days_in_month,
            rows=tuple(grid_rows),
        )

    def defaulters(
        self,
        actor: User | None,
        *,
        academic_year_id: int,
        section_id: int,
        threshold: float,
        month: str,
    ) -> list[AttendanceDefaulter]:
        """Return students whose monthly attendance percentage is strictly below threshold."""
        grid = self.monthly_grid(
            actor, academic_year_id=academic_year_id, section_id=section_id, month=month
        )
        result = [
            AttendanceDefaulter(
                student_id=r.student_id,
                admission_no=r.admission_no,
                full_name=r.full_name,
                roll_no=r.roll_no,
                attended_days=r.attended_days,
                total_days=r.total_days,
                percentage=r.percentage,
            )
            for r in grid.rows
            if r.total_days > 0 and r.percentage < threshold
        ]
        result.sort(key=lambda d: (d.percentage, d.full_name))
        return result
