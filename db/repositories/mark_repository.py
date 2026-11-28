"""SQLite repository for bulk marks entry and retrieval."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso


class MarkRepository:
    """Manages SQL upserts and reads for the marks table."""

    def upsert_bulk(
        self,
        conn: sqlite3.Connection,
        *,
        exam_id: int,
        entered_by_user_id: int,
        entries: list[tuple[int, int, float, float, int, str]],
    ) -> int:
        """Bulk upsert (student_id, subject_id, theory, practical, is_absent, remarks) rows."""
        now = utc_now_iso()
        payload = [
            (exam_id, sid, sub_id, th, pr, absent, rem, entered_by_user_id, now, now)
            for sid, sub_id, th, pr, absent, rem in entries
        ]
        conn.executemany(
            """
            INSERT INTO marks (
                exam_id, student_id, subject_id, theory_marks, practical_marks,
                is_absent, remarks, entered_by_user_id, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(exam_id, student_id, subject_id)
            DO UPDATE SET
                theory_marks = excluded.theory_marks,
                practical_marks = excluded.practical_marks,
                is_absent = excluded.is_absent,
                remarks = excluded.remarks,
                entered_by_user_id = excluded.entered_by_user_id,
                updated_at = excluded.updated_at;
            """,
            payload,
        )
        return len(payload)

    def get_student_marks(
        self, conn: sqlite3.Connection, *, exam_id: int, student_id: int
    ) -> dict[int, sqlite3.Row]:
        """Return {subject_id: row} for one student in an exam."""
        rows = conn.execute(
            "SELECT * FROM marks WHERE exam_id = ? AND student_id = ?;",
            (exam_id, student_id),
        ).fetchall()
        return {int(r["subject_id"]): r for r in rows}

    def get_section_marks(
        self, conn: sqlite3.Connection, *, exam_id: int, student_ids: list[int]
    ) -> dict[int, dict[int, sqlite3.Row]]:
        """Batch-fetch marks for an entire section to keep 60-student ranking & PDF export fast."""
        if not student_ids:
            return {}
        placeholders = ", ".join("?" for _ in student_ids)
        rows = conn.execute(
            f"SELECT * FROM marks WHERE exam_id = ? AND student_id IN ({placeholders});",
            [exam_id, *student_ids],
        ).fetchall()
        result: dict[int, dict[int, sqlite3.Row]] = {}
        for r in rows:
            result.setdefault(int(r["student_id"]), {})[int(r["subject_id"])] = r
        return result
