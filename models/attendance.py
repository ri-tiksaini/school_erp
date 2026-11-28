"""Attendance sheet, defaulter, and monthly grid dataclasses."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class AttendanceEntry:
    """Single student attendance mark submitted to AttendanceService."""

    student_id: int
    status: str  # "P", "A", "L", "E"
    remarks: str = ""


@dataclass(frozen=True, slots=True)
class AttendanceSheetRow:
    """Roster row pre-filled with existing status for the marking screen."""

    student_id: int
    admission_no: str
    full_name: str
    roll_no: int | None
    status: str = "P"
    remarks: str = ""


@dataclass(frozen=True, slots=True)
class AttendanceSheet:
    """Complete marking sheet for one section and date."""

    academic_year_id: int
    section_id: int
    section_label: str
    att_date: str
    period_no: int
    is_locked: bool
    rows: tuple[AttendanceSheetRow, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class AttendanceDefaulter:
    """Student whose attendance percentage falls below the configured threshold."""

    student_id: int
    admission_no: str
    full_name: str
    roll_no: int | None
    attended_days: int
    total_days: int
    percentage: float


@dataclass(frozen=True, slots=True)
class MonthlyGridRow:
    """One student's day-by-day status map for a given YYYY-MM month."""

    student_id: int
    admission_no: str
    full_name: str
    roll_no: int | None
    days: dict[int, str]
    attended_days: int
    total_days: int
    percentage: float


@dataclass(frozen=True, slots=True)
class MonthlyAttendanceGrid:
    """Students x days matrix used by AttendanceReportView and attendance_sheet_pdf."""

    academic_year_id: int
    section_id: int
    section_label: str
    month: str  # YYYY-MM
    days_in_month: int
    rows: tuple[MonthlyGridRow, ...] = field(default_factory=tuple)
