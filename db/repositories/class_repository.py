"""SQLite repository for academic years, classes, sections, and teacher allocations."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso
from models.academic_year import AcademicYear
from models.class_section import SchoolClass, Section, TeacherAllocation


class ClassRepository:
    """Handles SQL queries for academic_years, school_classes, sections, and teacher_allocations."""

    def insert_academic_year(
        self,
        conn: sqlite3.Connection,
        *,
        name: str,
        start_date: str,
        end_date: str,
        is_current: bool,
    ) -> int:
        """Create an academic year row and optionally mark it current."""
        now = utc_now_iso()
        if is_current:
            conn.execute("UPDATE academic_years SET is_current = 0, updated_at = ?;", (now,))
        cur = conn.execute(
            """
            INSERT INTO academic_years (name, start_date, end_date, is_current, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (name, start_date, end_date, 1 if is_current else 0, now, now),
        )
        return int(cur.lastrowid)

    def set_current_year(self, conn: sqlite3.Connection, year_id: int) -> None:
        """Mark one academic year as the active school session."""
        now = utc_now_iso()
        conn.execute("UPDATE academic_years SET is_current = 0, updated_at = ?;", (now,))
        conn.execute(
            "UPDATE academic_years SET is_current = 1, updated_at = ? WHERE id = ?;",
            (now, year_id),
        )

    def get_current_year(self, conn: sqlite3.Connection) -> AcademicYear | None:
        """Return the currently active academic year, or None."""
        row = conn.execute(
            "SELECT * FROM academic_years WHERE is_current = 1 LIMIT 1;"
        ).fetchone()
        if row is None:
            return None
        return AcademicYear(
            id=int(row["id"]),
            name=str(row["name"]),
            start_date=str(row["start_date"]),
            end_date=str(row["end_date"]),
            is_current=bool(row["is_current"]),
        )

    def list_academic_years(self, conn: sqlite3.Connection) -> list[AcademicYear]:
        """List all configured academic years newest first."""
        rows = conn.execute("SELECT * FROM academic_years ORDER BY start_date DESC;").fetchall()
        return [
            AcademicYear(
                id=int(r["id"]),
                name=str(r["name"]),
                start_date=str(r["start_date"]),
                end_date=str(r["end_date"]),
                is_current=bool(r["is_current"]),
            )
            for r in rows
        ]

    def insert_class(self, conn: sqlite3.Connection, *, name: str, grade_order: int) -> int:
        """Create a school class (grade level)."""
        cur = conn.execute(
            "INSERT INTO school_classes (name, grade_order, created_at) VALUES (?, ?, ?);",
            (name, grade_order, utc_now_iso()),
        )
        return int(cur.lastrowid)

    def list_classes(self, conn: sqlite3.Connection) -> list[SchoolClass]:
        """List all classes ordered by grade_order."""
        rows = conn.execute("SELECT * FROM school_classes ORDER BY grade_order ASC;").fetchall()
        return [
            SchoolClass(id=int(r["id"]), name=str(r["name"]), grade_order=int(r["grade_order"]))
            for r in rows
        ]

    def insert_section(
        self,
        conn: sqlite3.Connection,
        *,
        class_id: int,
        name: str,
        capacity: int = 60,
        class_teacher_user_id: int | None = None,
    ) -> int:
        """Create a section inside a class."""
        cur = conn.execute(
            """
            INSERT INTO sections (class_id, name, capacity, class_teacher_user_id, created_at)
            VALUES (?, ?, ?, ?, ?);
            """,
            (class_id, name, capacity, class_teacher_user_id, utc_now_iso()),
        )
        return int(cur.lastrowid)

    def list_sections(
        self, conn: sqlite3.Connection, *, class_id: int | None = None
    ) -> list[Section]:
        """List sections joined with class names, optionally filtered by class_id."""
        if class_id is not None:
            rows = conn.execute(
                """
                SELECT sec.*, c.name AS class_name
                FROM sections sec
                JOIN school_classes c ON c.id = sec.class_id
                WHERE sec.class_id = ?
                ORDER BY sec.name ASC;
                """,
                (class_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT sec.*, c.name AS class_name
                FROM sections sec
                JOIN school_classes c ON c.id = sec.class_id
                ORDER BY c.grade_order ASC, sec.name ASC;
                """
            ).fetchall()
        return [
            Section(
                id=int(r["id"]),
                class_id=int(r["class_id"]),
                class_name=str(r["class_name"]),
                name=str(r["name"]),
                capacity=int(r["capacity"]),
                class_teacher_user_id=(
                    int(r["class_teacher_user_id"]) if r["class_teacher_user_id"] is not None else None
                ),
            )
            for r in rows
        ]

    def upsert_teacher_allocation(
        self,
        conn: sqlite3.Connection,
        *,
        academic_year_id: int,
        section_id: int,
        subject_id: int,
        teacher_user_id: int,
    ) -> int:
        """Assign a teacher to a (section, subject) pair for an academic year."""
        conn.execute(
            """
            INSERT INTO teacher_allocations (
                academic_year_id, section_id, subject_id, teacher_user_id, created_at
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(academic_year_id, section_id, subject_id)
            DO UPDATE SET teacher_user_id = excluded.teacher_user_id;
            """,
            (academic_year_id, section_id, subject_id, teacher_user_id, utc_now_iso()),
        )
        row = conn.execute(
            """
            SELECT id FROM teacher_allocations
            WHERE academic_year_id = ? AND section_id = ? AND subject_id = ?;
            """,
            (academic_year_id, section_id, subject_id),
        ).fetchone()
        return int(row["id"])

    def list_teacher_allocations(
        self, conn: sqlite3.Connection, academic_year_id: int
    ) -> list[TeacherAllocation]:
        """Return joined teacher allocations for an academic year."""
        rows = conn.execute(
            """
            SELECT ta.id, ta.academic_year_id, ta.section_id,
                   c.name || '-' || sec.name AS section_label,
                   ta.subject_id, sub.name AS subject_name,
                   ta.teacher_user_id, u.full_name AS teacher_name
            FROM teacher_allocations ta
            JOIN sections sec ON sec.id = ta.section_id
            JOIN school_classes c ON c.id = sec.class_id
            JOIN subjects sub ON sub.id = ta.subject_id
            JOIN users u ON u.id = ta.teacher_user_id
            WHERE ta.academic_year_id = ?
            ORDER BY c.grade_order ASC, sec.name ASC, sub.name ASC;
            """,
            (academic_year_id,),
        ).fetchall()
        return [
            TeacherAllocation(
                id=int(r["id"]),
                academic_year_id=int(r["academic_year_id"]),
                section_id=int(r["section_id"]),
                section_label=str(r["section_label"]),
                subject_id=int(r["subject_id"]),
                subject_name=str(r["subject_name"]),
                teacher_user_id=int(r["teacher_user_id"]),
                teacher_name=str(r["teacher_name"]),
            )
            for r in rows
        ]

    def assigned_section_ids_for_teacher(
        self, conn: sqlite3.Connection, teacher_user_id: int
    ) -> tuple[int, ...]:
        """Return distinct section IDs taught by a teacher in the current academic year."""
        rows = conn.execute(
            """
            SELECT DISTINCT ta.section_id
            FROM teacher_allocations ta
            JOIN academic_years ay ON ay.id = ta.academic_year_id
            WHERE ta.teacher_user_id = ? AND ay.is_current = 1
            ORDER BY ta.section_id ASC;
            """,
            (teacher_user_id,),
        ).fetchall()
        return tuple(int(r["section_id"]) for r in rows)
    def delete_academic_year(self, conn: sqlite3.Connection, year_id: int) -> bool:
        cur = conn.execute("DELETE FROM academic_years WHERE id = ?;", (year_id,))
        return cur.rowcount > 0

    def delete_class(self, conn: sqlite3.Connection, class_id: int) -> bool:
        cur = conn.execute("DELETE FROM school_classes WHERE id = ?;", (class_id,))
        return cur.rowcount > 0

    def delete_section(self, conn: sqlite3.Connection, section_id: int) -> bool:
        cur = conn.execute("DELETE FROM sections WHERE id = ?;", (section_id,))
        return cur.rowcount > 0
