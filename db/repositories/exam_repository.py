"""SQLite repository for exams and exam_subjects."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso
from models.exam import Exam, ExamSubject


class ExamRepository:
    """Manages SQL queries for exams and per-class exam subject configurations."""

    def insert_exam(
        self,
        conn: sqlite3.Connection,
        *,
        academic_year_id: int,
        name: str,
        term: str,
        start_date: str | None,
        end_date: str | None,
        grading_scheme: str,
        best_of_n: int | None,
    ) -> int:
        """Create an exam row and return its generated ID."""
        now = utc_now_iso()
        cur = conn.execute(
            """
            INSERT INTO exams (
                academic_year_id, name, term, start_date, end_date,
                grading_scheme, best_of_n, is_published, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?);
            """,
            (academic_year_id, name, term, start_date, end_date, grading_scheme, best_of_n, now, now),
        )
        return int(cur.lastrowid)

    def get_by_id(self, conn: sqlite3.Connection, exam_id: int) -> Exam | None:
        """Fetch an exam by primary key."""
        row = conn.execute("SELECT * FROM exams WHERE id = ?;", (exam_id,)).fetchone()
        if row is None:
            return None
        return Exam(
            id=int(row["id"]),
            academic_year_id=int(row["academic_year_id"]),
            name=str(row["name"]),
            term=str(row["term"]),
            start_date=row["start_date"],
            end_date=row["end_date"],
            grading_scheme=str(row["grading_scheme"]),
            best_of_n=int(row["best_of_n"]) if row["best_of_n"] is not None else None,
            is_published=bool(row["is_published"]),
        )

    def list_by_year(self, conn: sqlite3.Connection, academic_year_id: int) -> list[Exam]:
        """List exams for an academic year."""
        rows = conn.execute(
            "SELECT * FROM exams WHERE academic_year_id = ? ORDER BY id DESC;",
            (academic_year_id,),
        ).fetchall()
        return [
            Exam(
                id=int(r["id"]),
                academic_year_id=int(r["academic_year_id"]),
                name=str(r["name"]),
                term=str(r["term"]),
                start_date=r["start_date"],
                end_date=r["end_date"],
                grading_scheme=str(r["grading_scheme"]),
                best_of_n=int(r["best_of_n"]) if r["best_of_n"] is not None else None,
                is_published=bool(r["is_published"]),
            )
            for r in rows
        ]

    def upsert_exam_subject(
        self,
        conn: sqlite3.Connection,
        *,
        exam_id: int,
        class_id: int,
        subject_id: int,
        max_theory: float,
        max_practical: float,
        pass_marks: float,
    ) -> int:
        """Configure theory/practical max marks and pass threshold for a subject in an exam."""
        conn.execute(
            """
            INSERT INTO exam_subjects (
                exam_id, class_id, subject_id, max_theory, max_practical, pass_marks
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(exam_id, class_id, subject_id)
            DO UPDATE SET
                max_theory = excluded.max_theory,
                max_practical = excluded.max_practical,
                pass_marks = excluded.pass_marks;
            """,
            (exam_id, class_id, subject_id, max_theory, max_practical, pass_marks),
        )
        row = conn.execute(
            """
            SELECT id FROM exam_subjects
            WHERE exam_id = ? AND class_id = ? AND subject_id = ?;
            """,
            (exam_id, class_id, subject_id),
        ).fetchone()
        return int(row["id"])

    def list_exam_subjects(
        self, conn: sqlite3.Connection, *, exam_id: int, class_id: int
    ) -> list[ExamSubject]:
        """Return configured subjects for a given exam and class."""
        rows = conn.execute(
            """
            SELECT es.*, sub.code AS subject_code, sub.name AS subject_name
            FROM exam_subjects es
            JOIN subjects sub ON sub.id = es.subject_id
            WHERE es.exam_id = ? AND es.class_id = ?
            ORDER BY sub.code ASC;
            """,
            (exam_id, class_id),
        ).fetchall()
        return [
            ExamSubject(
                id=int(r["id"]),
                exam_id=int(r["exam_id"]),
                class_id=int(r["class_id"]),
                subject_id=int(r["subject_id"]),
                subject_code=str(r["subject_code"]),
                subject_name=str(r["subject_name"]),
                max_theory=float(r["max_theory"]),
                max_practical=float(r["max_practical"]),
                pass_marks=float(r["pass_marks"]),
            )
            for r in rows
        ]
    def delete_exam(self, conn: sqlite3.Connection, exam_id: int) -> bool:
        conn.execute("DELETE FROM exam_subjects WHERE exam_id = ?;", (exam_id,))
        cur = conn.execute("DELETE FROM exams WHERE id = ?;", (exam_id,))
        return cur.rowcount > 0
