"""Timetable slot and daily substitution dataclasses."""

from __future__ import annotations

from dataclasses import dataclass

DAY_NAMES: dict[int, str] = {
    1: "Monday",
    2: "Tuesday",
    3: "Wednesday",
    4: "Thursday",
    5: "Friday",
    6: "Saturday",
}


@dataclass(frozen=True, slots=True)
class TimetableSlot:
    """Single scheduled period in a weekly timetable."""

    id: int
    academic_year_id: int
    section_id: int
    section_label: str
    day_of_week: int
    period_no: int
    subject_id: int
    subject_code: str
    subject_name: str
    teacher_user_id: int
    teacher_name: str
    room_no: str = ""


@dataclass(frozen=True, slots=True)
class Substitution:
    """One-day teacher substitution covering a scheduled TimetableSlot."""

    id: int
    slot_id: int
    sub_date: str
    day_of_week: int
    period_no: int
    section_label: str
    subject_name: str
    original_teacher_name: str
    substitute_teacher_user_id: int
    substitute_teacher_name: str
    reason: str = ""
