"""SQLite repository for student enrollments, bulk inserts, mid-year transfers, and rosters."""

from __future__ import annotations

import sqlite3
from typing import Any

from db.repositories.base_repository import utc_now_iso
from models.enrollment import Enrollment, EnrollmentRow


class EnrollmentRepository:
    """Manages active and historical student enrollment rows."""

    def get_active(
        self, conn: sqlite3.Connection, *, student_id: int, academic_year_id: int
    ) -> Enrollment | None:
        """Fetch a student's active enrollment in a given academic year."""
        row = conn.execute(
            """
            SELECT e.*, c.name || '-' || sec.name AS section_label
            FROM enrollments e
            JOIN sections sec ON sec.id = e.section_id
            JOIN school_classes c ON c.id = sec.class_id
            WHERE e.student_id = ? AND e.academic_year_id = ? AND e.status = 'ACTIVE'
            LIMIT 1;
            """,
            (student_id, academic_year_id),
        ).fetchone()
        if row is None:
            return None
        return Enrollment(
            id=int(row["id"]),
            student_id=int(row["student_id"]),
            academic_year_id=int(row["academic_year_id"]),
            section_id=int(row["section_id"]),
            section_label=str(row["section_label"]),
            roll_no=int(row["roll_no"]) if row["roll_no"] is not None else None,
            status=str(row["status"]),
            enrolled_on=str(row["enrolled_on"]),
            ended_on=row["ended_on"],
            transfer_reason=row["transfer_reason"],
        )

    def next_roll_no(
        self, conn: sqlite3.Connection, *, academic_year_id: int, section_id: int
    ) -> int:
        """Compute the next sequential roll number inside a section."""
        row = conn.execute(
            """
            SELECT COALESCE(MAX(roll_no), 0) AS max_roll
            FROM enrollments
            WHERE academic_year_id = ? AND section_id = ?;
            """,
            (academic_year_id, section_id),
        ).fetchone()
        return int(row["max_roll"]) + 1

    def insert(
        self,
        conn: sqlite3.Connection,
        *,
        student_id: int,
        academic_year_id: int,
        section_id: int,
        roll_no: int | None,
        enrolled_on: str,
    ) -> int:
        """Insert a single active enrollment row."""
        now = utc_now_iso()
        cur = conn.execute(
            """
            INSERT INTO enrollments (
                student_id, academic_year_id, section_id, roll_no,
                status, enrolled_on, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?, ?);
            """,
            (student_id, academic_year_id, section_id, roll_no, enrolled_on, now, now),
        )
        return int(cur.lastrowid)

    def bulk_insert(self, conn: sqlite3.Connection, rows: list[tuple[Any, ...]]) -> int:
        """Fast executemany bulk enrollment insert inside a single transaction."""
        conn.executemany(
            """
            INSERT INTO enrollments (
                student_id, academic_year_id, section_id, roll_no,
                status, enrolled_on, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?, ?);
            """,
            rows,
        )
        return len(rows)

    def close_enrollment(
        self,
        conn: sqlite3.Connection,
        enrollment_id: int,
        *,
        new_status: str,
        ended_on: str,
        reason: str | None = None,
    ) -> None:
        """Close an active enrollment as TRANSFERRED, COMPLETED, or WITHDRAWN while preserving history."""
        conn.execute(
            """
            UPDATE enrollments
            SET status = ?, ended_on = ?, transfer_reason = ?, updated_at = ?
            WHERE id = ?;
            """,
            (new_status, ended_on, reason, utc_now_iso(), enrollment_id),
        )

    def history_for_student(self, conn: sqlite3.Connection, student_id: int) -> list[Enrollment]:
        """Return complete enrollment history for a student in chronological order."""
        rows = conn.execute(
            """
            SELECT e.*, c.name || '-' || sec.name AS section_label
            FROM enrollments e
            JOIN sections sec ON sec.id = e.section_id
            JOIN school_classes c ON c.id = sec.class_id
            WHERE e.student_id = ?
            ORDER BY e.enrolled_on ASC, e.id ASC;
            """,
            (student_id,),
        ).fetchall()
        return [
            Enrollment(
                id=int(r["id"]),
                student_id=int(r["student_id"]),
                academic_year_id=int(r["academic_year_id"]),
                section_id=int(r["section_id"]),
                section_label=str(r["section_label"]),
                roll_no=int(r["roll_no"]) if r["roll_no"] is not None else None,
                status=str(r["status"]),
                enrolled_on=str(r["enrolled_on"]),
                ended_on=r["ended_on"],
                transfer_reason=r["transfer_reason"],
            )
            for r in rows
        ]

    def roster_for_section(
        self, conn: sqlite3.Connection, *, academic_year_id: int, section_id: int
    ) -> list[EnrollmentRow]:
        """Return active students enrolled in a section ordered by roll number and name."""
        rows = conn.execute(
            """
            SELECT e.id AS enrollment_id, s.id AS student_id, s.admission_no, s.full_name,
                   e.section_id, c.name || '-' || sec.name AS section_label,
                   e.roll_no, e.status
            FROM enrollments e
            JOIN students s ON s.id = e.student_id
            JOIN sections sec ON sec.id = e.section_id
            JOIN school_classes c ON c.id = sec.class_id
            WHERE e.academic_year_id = ?
              AND e.section_id = ?
              AND e.status = 'ACTIVE'
              AND s.deleted_at IS NULL
            ORDER BY COALESCE(e.roll_no, 999999) ASC, s.full_name ASC;
            """,
            (academic_year_id, section_id),
        ).fetchall()
        return [
            EnrollmentRow(
                enrollment_id=int(r["enrollment_id"]),
                student_id=int(r["student_id"]),
                admission_no=str(r["admission_no"]),
                full_name=str(r["full_name"]),
                section_id=int(r["section_id"]),
                section_label=str(r["section_label"]),
                roll_no=int(r["roll_no"]) if r["roll_no"] is not None else None,
                status=str(r["status"]),
            )
            for r in rows
        ]
