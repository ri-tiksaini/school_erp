"""SQLite repository for staff directory records."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso
from models.staff import Staff


def _row_to_staff(row: sqlite3.Row) -> Staff:
    return Staff(
        id=int(row["id"]),
        employee_code=str(row["employee_code"]),
        full_name=str(row["full_name"]),
        department=str(row["department"]),
        designation=str(row["designation"]),
        phone=str(row["phone"]),
        email=str(row["email"]),
        joining_date=str(row["joining_date"]),
        photo_rel_path=row["photo_rel_path"],
        bank_details=row["bank_details_encrypted"],
        is_active=bool(row["is_active"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


class StaffRepository:
    """Encapsulates all SQL queries for the staff table."""

    def insert(
        self,
        conn: sqlite3.Connection,
        *,
        employee_code: str,
        full_name: str,
        department: str,
        designation: str,
        phone: str,
        email: str,
        joining_date: str,
        photo_rel_path: str | None,
        bank_details_encrypted: str | None,
    ) -> int:
        """Insert a staff member and return the generated ID."""
        now = utc_now_iso()
        cur = conn.execute(
            """
            INSERT INTO staff (
                employee_code, full_name, department, designation,
                phone, email, joining_date, photo_rel_path,
                bank_details_encrypted, is_active, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?);
            """,
            (
                employee_code,
                full_name,
                department,
                designation,
                phone,
                email,
                joining_date,
                photo_rel_path,
                bank_details_encrypted,
                now,
                now,
            ),
        )
        return int(cur.lastrowid)

    def get_by_id(self, conn: sqlite3.Connection, staff_id: int) -> Staff | None:
        """Fetch a non-deleted staff member by primary key."""
        row = conn.execute(
            "SELECT * FROM staff WHERE id = ? AND deleted_at IS NULL;",
            (staff_id,),
        ).fetchone()
        return _row_to_staff(row) if row is not None else None

    def list_all(self, conn: sqlite3.Connection, *, include_inactive: bool = False) -> list[Staff]:
        """List staff ordered alphabetically by full name."""
        if include_inactive:
            rows = conn.execute(
                "SELECT * FROM staff WHERE deleted_at IS NULL ORDER BY full_name ASC;"
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM staff WHERE deleted_at IS NULL AND is_active = 1 ORDER BY full_name ASC;"
            ).fetchall()
        return [_row_to_staff(r) for r in rows]

    def set_active(self, conn: sqlite3.Connection, staff_id: int, is_active: bool) -> None:
        """Toggle staff active flag without deleting payroll/attendance history."""
        conn.execute(
            "UPDATE staff SET is_active = ?, updated_at = ? WHERE id = ?;",
            (1 if is_active else 0, utc_now_iso(), staff_id),
        )
    def update(
        self,
        conn: sqlite3.Connection,
        staff_id: int,
        *,
        full_name: str,
        designation: str,
        department: str,
        phone: str,
        email: str,
    ) -> bool:
        cur = conn.execute(
            """
            UPDATE staff
            SET full_name = ?, designation = ?, department = ?, phone = ?, email = ?,
                updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
            WHERE id = ?;
            """,
            (full_name, designation, department, phone, email, staff_id),
        )
        return cur.rowcount > 0

    def delete_hard(self, conn: sqlite3.Connection, staff_id: int) -> bool:
        cur = conn.execute("DELETE FROM staff WHERE id = ?;", (staff_id,))
        return cur.rowcount > 0
