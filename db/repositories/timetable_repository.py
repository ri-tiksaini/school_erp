"""SQLite repository for timetable slots, clash detection queries, and substitutions."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso
from models.timetable import Substitution, TimetableSlot


def _row_to_slot(r: sqlite3.Row) -> TimetableSlot:
    return TimetableSlot(
        id=int(r["id"]),
        academic_year_id=int(r["academic_year_id"]),
        section_id=int(r["section_id"]),
        section_label=str(r["section_label"]),
        day_of_week=int(r["day_of_week"]),
        period_no=int(r["period_no"]),
        subject_id=int(r["subject_id"]),
        subject_code=str(r["subject_code"]),
        subject_name=str(r["subject_name"]),
        teacher_user_id=int(r["teacher_user_id"]),
        teacher_name=str(r["teacher_name"]),
        room_no=str(r["room_no"]),
    )


_SLOT_SELECT = """
SELECT
    t.*,
    c.name || '-' || sec.name AS section_label,
    sub.code AS subject_code,
    sub.name AS subject_name,
    u.full_name AS teacher_name
FROM timetable_slots t
JOIN sections sec ON sec.id = t.section_id
JOIN school_classes c ON c.id = sec.class_id
JOIN subjects sub ON sub.id = t.subject_id
JOIN users u ON u.id = t.teacher_user_id
"""


class TimetableRepository:
    """Encapsulates all SQL queries for timetable_slots and timetable_substitutions."""

    def find_section_clash(
        self, conn: sqlite3.Connection, *, academic_year_id: int, section_id: int, day_of_week: int, period_no: int
    ) -> TimetableSlot | None:
        row = conn.execute(
            f"{_SLOT_SELECT} WHERE t.academic_year_id = ? AND t.section_id = ? AND t.day_of_week = ? AND t.period_no = ?;",
            (academic_year_id, section_id, day_of_week, period_no),
        ).fetchone()
        return _row_to_slot(row) if row is not None else None

    def find_teacher_clash(
        self, conn: sqlite3.Connection, *, academic_year_id: int, teacher_user_id: int, day_of_week: int, period_no: int
    ) -> TimetableSlot | None:
        row = conn.execute(
            f"{_SLOT_SELECT} WHERE t.academic_year_id = ? AND t.teacher_user_id = ? AND t.day_of_week = ? AND t.period_no = ?;",
            (academic_year_id, teacher_user_id, day_of_week, period_no),
        ).fetchone()
        return _row_to_slot(row) if row is not None else None

    def find_room_clash(
        self, conn: sqlite3.Connection, *, academic_year_id: int, room_no: str, day_of_week: int, period_no: int
    ) -> TimetableSlot | None:
        if not room_no:
            return None
        row = conn.execute(
            f"{_SLOT_SELECT} WHERE t.academic_year_id = ? AND LOWER(t.room_no) = LOWER(?) AND t.day_of_week = ? AND t.period_no = ?;",
            (academic_year_id, room_no, day_of_week, period_no),
        ).fetchone()
        return _row_to_slot(row) if row is not None else None

    def insert_slot(
        self,
        conn: sqlite3.Connection,
        *,
        academic_year_id: int,
        section_id: int,
        day_of_week: int,
        period_no: int,
        subject_id: int,
        teacher_user_id: int,
        room_no: str,
    ) -> int:
        now = utc_now_iso()
        cur = conn.execute(
            """
            INSERT INTO timetable_slots (
                academic_year_id, section_id, day_of_week, period_no,
                subject_id, teacher_user_id, room_no, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (academic_year_id, section_id, day_of_week, period_no, subject_id, teacher_user_id, room_no, now, now),
        )
        return int(cur.lastrowid)

    def get_slot(self, conn: sqlite3.Connection, slot_id: int) -> TimetableSlot | None:
        row = conn.execute(f"{_SLOT_SELECT} WHERE t.id = ?;", (slot_id,)).fetchone()
        return _row_to_slot(row) if row is not None else None

    def delete_slot(self, conn: sqlite3.Connection, slot_id: int) -> None:
        conn.execute("DELETE FROM timetable_slots WHERE id = ?;", (slot_id,))

    def list_for_section(
        self, conn: sqlite3.Connection, *, academic_year_id: int, section_id: int
    ) -> list[TimetableSlot]:
        rows = conn.execute(
            f"{_SLOT_SELECT} WHERE t.academic_year_id = ? AND t.section_id = ? ORDER BY t.day_of_week ASC, t.period_no ASC;",
            (academic_year_id, section_id),
        ).fetchall()
        return [_row_to_slot(r) for r in rows]

    def list_for_teacher(
        self, conn: sqlite3.Connection, *, academic_year_id: int, teacher_user_id: int
    ) -> list[TimetableSlot]:
        rows = conn.execute(
            f"{_SLOT_SELECT} WHERE t.academic_year_id = ? AND t.teacher_user_id = ? ORDER BY t.day_of_week ASC, t.period_no ASC;",
            (academic_year_id, teacher_user_id),
        ).fetchall()
        return [_row_to_slot(r) for r in rows]

    def has_substitution_clash(
        self, conn: sqlite3.Connection, *, sub_date: str, period_no: int, substitute_teacher_user_id: int
    ) -> bool:
        row = conn.execute(
            """
            SELECT 1
            FROM timetable_substitutions ts
            JOIN timetable_slots s ON s.id = ts.slot_id
            WHERE ts.sub_date = ?
              AND s.period_no = ?
              AND ts.substitute_teacher_user_id = ?
            LIMIT 1;
            """,
            (sub_date, period_no, substitute_teacher_user_id),
        ).fetchone()
        return row is not None

    def upsert_substitution(
        self,
        conn: sqlite3.Connection,
        *,
        slot_id: int,
        sub_date: str,
        substitute_teacher_user_id: int,
        reason: str,
        created_by_user_id: int,
    ) -> int:
        conn.execute(
            """
            INSERT INTO timetable_substitutions (
                slot_id, sub_date, substitute_teacher_user_id, reason, created_by_user_id, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(slot_id, sub_date)
            DO UPDATE SET
                substitute_teacher_user_id = excluded.substitute_teacher_user_id,
                reason = excluded.reason;
            """,
            (slot_id, sub_date, substitute_teacher_user_id, reason, created_by_user_id, utc_now_iso()),
        )
        row = conn.execute(
            "SELECT id FROM timetable_substitutions WHERE slot_id = ? AND sub_date = ?;",
            (slot_id, sub_date),
        ).fetchone()
        return int(row["id"])

    def list_substitutions_for_date(self, conn: sqlite3.Connection, sub_date: str) -> list[Substitution]:
        rows = conn.execute(
            """
            SELECT
                ts.id, ts.slot_id, ts.sub_date, ts.substitute_teacher_user_id, ts.reason,
                t.day_of_week, t.period_no,
                c.name || '-' || sec.name AS section_label,
                sub.name AS subject_name,
                orig.full_name AS original_teacher_name,
                repl.full_name AS substitute_teacher_name
            FROM timetable_substitutions ts
            JOIN timetable_slots t ON t.id = ts.slot_id
            JOIN sections sec ON sec.id = t.section_id
            JOIN school_classes c ON c.id = sec.class_id
            JOIN subjects sub ON sub.id = t.subject_id
            JOIN users orig ON orig.id = t.teacher_user_id
            JOIN users repl ON repl.id = ts.substitute_teacher_user_id
            WHERE ts.sub_date = ?
            ORDER BY t.period_no ASC, section_label ASC;
            """,
            (sub_date,),
        ).fetchall()
        return [
            Substitution(
                id=int(r["id"]),
                slot_id=int(r["slot_id"]),
                sub_date=str(r["sub_date"]),
                day_of_week=int(r["day_of_week"]),
                period_no=int(r["period_no"]),
                section_label=str(r["section_label"]),
                subject_name=str(r["subject_name"]),
                original_teacher_name=str(r["original_teacher_name"]),
                substitute_teacher_user_id=int(r["substitute_teacher_user_id"]),
                substitute_teacher_name=str(r["substitute_teacher_name"]),
                reason=str(r["reason"]),
            )
            for r in rows
        ]
