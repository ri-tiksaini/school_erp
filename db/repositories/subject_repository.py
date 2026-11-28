"""SQLite repository for subjects and class-subject mappings."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso
from models.subject import Subject


class SubjectRepository:
    """Manages subjects and their mapping onto school classes."""

    def insert(
        self,
        conn: sqlite3.Connection,
        *,
        code: str,
        name: str,
        is_elective: bool = False,
        max_marks: int = 100,
    ) -> int:
        """Create a subject record."""
        cur = conn.execute(
            """
            INSERT INTO subjects (code, name, is_elective, max_marks, created_at)
            VALUES (?, ?, ?, ?, ?);
            """,
            (code, name, 1 if is_elective else 0, max_marks, utc_now_iso()),
        )
        return int(cur.lastrowid)

    def list_all(self, conn: sqlite3.Connection) -> list[Subject]:
        """Return all subjects sorted by code."""
        rows = conn.execute("SELECT * FROM subjects ORDER BY code ASC;").fetchall()
        return [
            Subject(
                id=int(r["id"]),
                code=str(r["code"]),
                name=str(r["name"]),
                is_elective=bool(r["is_elective"]),
                max_marks=int(r["max_marks"]),
            )
            for r in rows
        ]

    def assign_to_class(self, conn: sqlite3.Connection, *, class_id: int, subject_id: int) -> None:
        """Map a subject to a class idempotently."""
        conn.execute(
            """
            INSERT INTO class_subjects (class_id, subject_id)
            VALUES (?, ?)
            ON CONFLICT(class_id, subject_id) DO NOTHING;
            """,
            (class_id, subject_id),
        )

    def list_for_class(self, conn: sqlite3.Connection, class_id: int) -> list[Subject]:
        """Return all subjects mapped to a specific class."""
        rows = conn.execute(
            """
            SELECT s.*
            FROM subjects s
            JOIN class_subjects cs ON cs.subject_id = s.id
            WHERE cs.class_id = ?
            ORDER BY s.code ASC;
            """,
            (class_id,),
        ).fetchall()
        return [
            Subject(
                id=int(r["id"]),
                code=str(r["code"]),
                name=str(r["name"]),
                is_elective=bool(r["is_elective"]),
                max_marks=int(r["max_marks"]),
            )
            for r in rows
        ]
    def delete_subject(self, conn: sqlite3.Connection, subject_id: int) -> bool:
        conn.execute("DELETE FROM class_subjects WHERE subject_id = ?;", (subject_id,))
        cur = conn.execute("DELETE FROM subjects WHERE id = ?;", (subject_id,))
        return cur.rowcount > 0
