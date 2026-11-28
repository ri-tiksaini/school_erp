"""SQLite repository for students, bulk inserts, and sibling lookups."""

from __future__ import annotations

import sqlite3
from typing import Any

from db.repositories.base_repository import utc_now_iso
from models.student import Student


def _row_to_student(row: sqlite3.Row) -> Student:
    return Student(
        id=int(row["id"]),
        admission_no=str(row["admission_no"]),
        first_name=str(row["first_name"]),
        last_name=str(row["last_name"]),
        full_name=str(row["full_name"]),
        dob=row["dob"],
        gender=str(row["gender"]),
        blood_group=str(row["blood_group"]),
        phone=str(row["phone"]),
        email=str(row["email"]),
        address=str(row["address"]),
        photo_rel_path=row["photo_rel_path"],
        status=str(row["status"]),
        admission_date=str(row["admission_date"]),
        medical_notes=row["medical_notes_encrypted"],
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


class StudentRepository:
    """Handles all SQL queries for the students table."""

    def insert(
        self,
        conn: sqlite3.Connection,
        *,
        admission_no: str,
        first_name: str,
        last_name: str,
        full_name: str,
        dob: str | None,
        gender: str,
        blood_group: str,
        phone: str,
        email: str,
        address: str,
        photo_rel_path: str | None,
        admission_date: str,
        medical_notes_encrypted: str | None,
    ) -> int:
        """Insert a single student row and return its generated ID."""
        now = utc_now_iso()
        cur = conn.execute(
            """
            INSERT INTO students (
                admission_no, first_name, last_name, full_name, dob, gender,
                blood_group, phone, email, address, photo_rel_path,
                status, admission_date, medical_notes_encrypted, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?, ?, ?);
            """,
            (
                admission_no,
                first_name,
                last_name,
                full_name,
                dob,
                gender,
                blood_group,
                phone,
                email,
                address,
                photo_rel_path,
                admission_date,
                medical_notes_encrypted,
                now,
                now,
            ),
        )
        return int(cur.lastrowid)

    def bulk_insert(self, conn: sqlite3.Connection, rows: list[tuple[Any, ...]]) -> int:
        """Fast executemany bulk insert for CSV/Excel imports inside a single transaction."""
        conn.executemany(
            """
            INSERT INTO students (
                admission_no, first_name, last_name, full_name, dob, gender,
                blood_group, phone, email, address, photo_rel_path,
                status, admission_date, medical_notes_encrypted, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?, ?, ?);
            """,
            rows,
        )
        return len(rows)

    def get_by_id(self, conn: sqlite3.Connection, student_id: int) -> Student | None:
        """Fetch a non-deleted student by ID."""
        row = conn.execute(
            "SELECT * FROM students WHERE id = ? AND deleted_at IS NULL;",
            (student_id,),
        ).fetchone()
        return _row_to_student(row) if row is not None else None

    def get_by_admission_no(self, conn: sqlite3.Connection, admission_no: str) -> Student | None:
        """Fetch a non-deleted student by exact admission number."""
        row = conn.execute(
            "SELECT * FROM students WHERE admission_no = ? AND deleted_at IS NULL;",
            (admission_no,),
        ).fetchone()
        return _row_to_student(row) if row is not None else None

    def list_all(self, conn: sqlite3.Connection, *, include_inactive: bool = False) -> list[Student]:
        """List students ordered by newest admission first."""
        if include_inactive:
            rows = conn.execute(
                "SELECT * FROM students WHERE deleted_at IS NULL ORDER BY id DESC;"
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM students WHERE deleted_at IS NULL AND status = 'ACTIVE' ORDER BY id DESC;"
            ).fetchall()
        return [_row_to_student(r) for r in rows]

    def update(self, conn: sqlite3.Connection, student_id: int, fields: dict[str, Any]) -> None:
        """Update whitelisted student columns with an updated_at timestamp."""
        allowed = {
            "first_name",
            "last_name",
            "full_name",
            "dob",
            "gender",
            "blood_group",
            "phone",
            "email",
            "address",
            "photo_rel_path",
            "medical_notes_encrypted",
            "status",
        }
        filtered = {k: v for k, v in fields.items() if k in allowed}
        if not filtered:
            return
        filtered["updated_at"] = utc_now_iso()
        assignments = ", ".join(f"{col} = ?" for col in filtered)
        params = list(filtered.values()) + [student_id]
        conn.execute(f"UPDATE students SET {assignments} WHERE id = ?;", params)

    def deactivate(self, conn: sqlite3.Connection, student_id: int) -> None:
        """Soft-deactivate a student without ever hard-deleting historical records."""
        now = utc_now_iso()
        conn.execute(
            "UPDATE students SET status = 'INACTIVE', updated_at = ? WHERE id = ?;",
            (now, student_id),
        )

    def siblings_of(self, conn: sqlite3.Connection, student_id: int) -> list[Student]:
        """Return other active students sharing at least one guardian with student_id."""
        rows = conn.execute(
            """
            SELECT DISTINCT s.*
            FROM students s
            JOIN student_guardians sg_other ON sg_other.student_id = s.id
            JOIN student_guardians sg_self ON sg_self.guardian_id = sg_other.guardian_id
            WHERE sg_self.student_id = ?
              AND s.id != ?
              AND s.deleted_at IS NULL
            ORDER BY s.full_name ASC;
            """,
            (student_id, student_id),
        ).fetchall()
        return [_row_to_student(r) for r in rows]
    def delete_hard(self, conn: sqlite3.Connection, student_id: int) -> bool:
        cur = conn.execute("DELETE FROM students WHERE id = ?;", (student_id,))
        return cur.rowcount > 0
