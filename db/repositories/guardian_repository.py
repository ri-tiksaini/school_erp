"""SQLite repository for guardians and student_guardians links."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso
from models.guardian import Guardian


class GuardianRepository:
    """Manages guardian records and many-to-many student relationships."""

    def insert(
        self,
        conn: sqlite3.Connection,
        *,
        full_name: str,
        phone: str,
        email: str,
        occupation: str,
        address: str,
    ) -> int:
        """Create a guardian row and return its ID."""
        now = utc_now_iso()
        cur = conn.execute(
            """
            INSERT INTO guardians (full_name, phone, email, occupation, address, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (full_name, phone, email, occupation, address, now, now),
        )
        return int(cur.lastrowid)

    def link_to_student(
        self,
        conn: sqlite3.Connection,
        *,
        student_id: int,
        guardian_id: int,
        relationship: str,
        is_primary: bool,
    ) -> None:
        """Link a guardian to a student (idempotent upsert)."""
        conn.execute(
            """
            INSERT INTO student_guardians (student_id, guardian_id, relationship, is_primary)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(student_id, guardian_id)
            DO UPDATE SET relationship = excluded.relationship, is_primary = excluded.is_primary;
            """,
            (student_id, guardian_id, relationship, 1 if is_primary else 0),
        )

    def list_for_student(self, conn: sqlite3.Connection, student_id: int) -> list[Guardian]:
        """Fetch all guardians linked to a student, primary first."""
        rows = conn.execute(
            """
            SELECT g.*, sg.relationship, sg.is_primary
            FROM guardians g
            JOIN student_guardians sg ON sg.guardian_id = g.id
            WHERE sg.student_id = ? AND g.deleted_at IS NULL
            ORDER BY sg.is_primary DESC, g.full_name ASC;
            """,
            (student_id,),
        ).fetchall()
        return [
            Guardian(
                id=int(r["id"]),
                full_name=str(r["full_name"]),
                phone=str(r["phone"]),
                email=str(r["email"]),
                occupation=str(r["occupation"]),
                address=str(r["address"]),
                relationship=str(r["relationship"]),
                is_primary=bool(r["is_primary"]),
            )
            for r in rows
        ]

    def find_by_phone(self, conn: sqlite3.Connection, phone: str) -> Guardian | None:
        """Find an existing guardian by phone number to link siblings automatically."""
        row = conn.execute(
            """
            SELECT * FROM guardians
            WHERE phone = ? AND phone != '' AND deleted_at IS NULL
            LIMIT 1;
            """,
            (phone,),
        ).fetchone()
        if row is None:
            return None
        return Guardian(
            id=int(row["id"]),
            full_name=str(row["full_name"]),
            phone=str(row["phone"]),
            email=str(row["email"]),
            occupation=str(row["occupation"]),
            address=str(row["address"]),
        )
