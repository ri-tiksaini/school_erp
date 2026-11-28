"""SQLite repository for daily/period attendance, day locks, and holidays."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso


class AttendanceRepository:
    """Encapsulates all SQL access for attendance_records, day locks, and holidays."""

    def is_holiday(self, conn: sqlite3.Connection, att_date: str) -> str | None:
        """Return holiday title if att_date is a configured holiday, else None."""
        row = conn.execute(
            "SELECT title FROM school_holidays WHERE holiday_date = ?;",
            (att_date,),
        ).fetchone()
        return str(row["title"]) if row is not None else None

    def add_holiday(self, conn: sqlite3.Connection, *, holiday_date: str, title: str) -> None:
        """Insert or update a school holiday."""
        conn.execute(
            """
            INSERT INTO school_holidays (holiday_date, title, created_at)
            VALUES (?, ?, ?)
            ON CONFLICT(holiday_date) DO UPDATE SET title = excluded.title;
            """,
            (holiday_date, title, utc_now_iso()),
        )

    def is_day_locked(self, conn: sqlite3.Connection, att_date: str) -> bool:
        """Check whether attendance edits for att_date require admin override."""
        row = conn.execute(
            "SELECT 1 FROM attendance_day_locks WHERE att_date = ?;",
            (att_date,),
        ).fetchone()
        return row is not None

    def lock_day(self, conn: sqlite3.Connection, *, att_date: str, user_id: int) -> None:
        """Lock an attendance date idempotently."""
        conn.execute(
            """
            INSERT INTO attendance_day_locks (att_date, locked_by_user_id, locked_at)
            VALUES (?, ?, ?)
            ON CONFLICT(att_date) DO NOTHING;
            """,
            (att_date, user_id, utc_now_iso()),
        )

    def get_marks_for_section_date(
        self,
        conn: sqlite3.Connection,
        *,
        section_id: int,
        att_date: str,
        period_no: int = 0,
    ) -> dict[int, tuple[str, str]]:
        """Return {student_id: (status, remarks)} for existing attendance rows."""
        rows = conn.execute(
            """
            SELECT student_id, status, remarks
            FROM attendance_records
            WHERE section_id = ? AND att_date = ? AND period_no = ?;
            """,
            (section_id, att_date, period_no),
        ).fetchall()
        return {int(r["student_id"]): (str(r["status"]), str(r["remarks"])) for r in rows}

    def upsert_bulk(
        self,
        conn: sqlite3.Connection,
        *,
        academic_year_id: int,
        section_id: int,
        att_date: str,
        period_no: int,
        marked_by_user_id: int,
        entries: list[tuple[int, str, str]],
    ) -> int:
        """Bulk upsert (student_id, status, remarks) tuples inside an active transaction."""
        now = utc_now_iso()
        payload = [
            (
                academic_year_id,
                section_id,
                student_id,
                att_date,
                period_no,
                status,
                remarks,
                marked_by_user_id,
                now,
                now,
            )
            for student_id, status, remarks in entries
        ]
        conn.executemany(
            """
            INSERT INTO attendance_records (
                academic_year_id, section_id, student_id, att_date, period_no,
                status, remarks, marked_by_user_id, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(student_id, att_date, period_no)
            DO UPDATE SET
                section_id = excluded.section_id,
                status = excluded.status,
                remarks = excluded.remarks,
                marked_by_user_id = excluded.marked_by_user_id,
                updated_at = excluded.updated_at;
            """,
            payload,
        )
        return len(payload)

    def student_counts_in_range(
        self,
        conn: sqlite3.Connection,
        *,
        student_id: int,
        start_date: str,
        end_date: str,
        period_no: int = 0,
    ) -> tuple[int, int]:
        """Return (attended_days, total_days) for a student over [start_date, end_date]."""
        row = conn.execute(
            """
            SELECT
                SUM(CASE WHEN status IN ('P', 'L') THEN 1 ELSE 0 END) AS attended,
                COUNT(*) AS total
            FROM attendance_records
            WHERE student_id = ?
              AND att_date BETWEEN ? AND ?
              AND period_no = ?;
            """,
            (student_id, start_date, end_date, period_no),
        ).fetchone()
        attended = int(row["attended"] or 0)
        total = int(row["total"] or 0)
        return attended, total

    def section_month_records(
        self,
        conn: sqlite3.Connection,
        *,
        section_id: int,
        month_prefix: str,
        period_no: int = 0,
    ) -> list[sqlite3.Row]:
        """Fetch all attendance rows for a section within a YYYY-MM month."""
        return conn.execute(
            """
            SELECT student_id, att_date, status
            FROM attendance_records
            WHERE section_id = ?
              AND att_date LIKE ?
              AND period_no = ?
            ORDER BY att_date ASC;
            """,
            (section_id, f"{month_prefix}-%", period_no),
        ).fetchall()
