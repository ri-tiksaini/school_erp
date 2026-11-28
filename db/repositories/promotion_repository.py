"""SQLite repository for batch student promotion, fee carry-forward, alumni, and 24h rollback."""

from __future__ import annotations

import sqlite3
from typing import Any

from db.repositories.base_repository import utc_now_iso
from models.student import Student


class PromotionRepository:
    """Handles all SQL queries for promotion previews, single-tx bulk execution, and rollback."""

    def active_enrollments_with_dues(
        self, conn: sqlite3.Connection, from_year_id: int
    ) -> list[sqlite3.Row]:
        return conn.execute(
            """
            SELECT
                e.id AS enrollment_id,
                e.student_id,
                s.admission_no,
                s.full_name,
                e.section_id,
                sec.name AS section_name,
                c.id AS class_id,
                c.name AS class_name,
                c.grade_order,
                COALESCE(dues.due_paise, 0) AS due_paise
            FROM enrollments e
            JOIN students s ON s.id = e.student_id
            JOIN sections sec ON sec.id = e.section_id
            JOIN school_classes c ON c.id = sec.class_id
            LEFT JOIN (
                SELECT student_id, SUM(billed_paise - concession_paise - paid_paise) AS due_paise
                FROM student_fee_ledgers
                WHERE academic_year_id = ?
                GROUP BY student_id
            ) dues ON dues.student_id = e.student_id
            WHERE e.academic_year_id = ?
              AND e.status = 'ACTIVE'
              AND s.deleted_at IS NULL
            ORDER BY c.grade_order ASC, sec.name ASC, s.id ASC;
            """,
            (from_year_id, from_year_id),
        ).fetchall()

    def sections_by_grade_and_name(
        self, conn: sqlite3.Connection
    ) -> dict[tuple[int, str], tuple[int, str]]:
        rows = conn.execute(
            """
            SELECT sec.id, c.grade_order, sec.name AS section_name, c.name || '-' || sec.name AS label
            FROM sections sec
            JOIN school_classes c ON c.id = sec.class_id;
            """
        ).fetchall()
        return {
            (int(r["grade_order"]), str(r["section_name"])): (int(r["id"]), str(r["label"]))
            for r in rows
        }

    def insert_batch(
        self,
        conn: sqlite3.Connection,
        *,
        from_year_id: int,
        to_year_id: int,
        promoted_count: int,
        graduated_count: int,
        held_back_count: int,
        carry_forward_total_paise: int,
        user_id: int,
    ) -> tuple[int, str]:
        now = utc_now_iso()
        cur = conn.execute(
            """
            INSERT INTO promotion_batches (
                from_year_id, to_year_id, promoted_count, graduated_count, held_back_count,
                carry_forward_total_paise, status, executed_by_user_id, executed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 'EXECUTED', ?, ?);
            """,
            (
                from_year_id,
                to_year_id,
                promoted_count,
                graduated_count,
                held_back_count,
                carry_forward_total_paise,
                user_id,
                now,
            ),
        )
        return int(cur.lastrowid), now

    def mark_enrollments_completed(
        self, conn: sqlite3.Connection, *, enrollment_ids: list[int], ended_on: str
    ) -> None:
        now = utc_now_iso()
        conn.executemany(
            "UPDATE enrollments SET status = 'COMPLETED', ended_on = ?, updated_at = ? WHERE id = ?;",
            [(ended_on, now, eid) for eid in enrollment_ids],
        )

    def insert_promoted_enrollment(
        self,
        conn: sqlite3.Connection,
        *,
        student_id: int,
        academic_year_id: int,
        section_id: int,
        roll_no: int,
        enrolled_on: str,
    ) -> int:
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

    def insert_carry_forward_ledger(
        self,
        conn: sqlite3.Connection,
        *,
        student_id: int,
        academic_year_id: int,
        due_date: str,
        amount_paise: int,
    ) -> int:
        now = utc_now_iso()
        cur = conn.execute(
            """
            INSERT INTO student_fee_ledgers (
                student_id, academic_year_id, head_id, head_name, due_date,
                billed_paise, concession_paise, paid_paise,
                late_fee_per_day_paise, is_proratable, created_at, updated_at
            )
            VALUES (?, ?, NULL, 'Previous Year Arrears', ?, ?, 0, 0, 0, 0, ?, ?);
            """,
            (student_id, academic_year_id, due_date, amount_paise, now, now),
        )
        return int(cur.lastrowid)

    def mark_students_alumni(self, conn: sqlite3.Connection, student_ids: list[int]) -> None:
        if not student_ids:
            return
        now = utc_now_iso()
        conn.executemany(
            "UPDATE students SET status = 'ALUMNI', updated_at = ? WHERE id = ?;",
            [(now, sid) for sid in student_ids],
        )

    def get_batch(self, conn: sqlite3.Connection, batch_id: int) -> sqlite3.Row | None:
        return conn.execute("SELECT * FROM promotion_batches WHERE id = ?;", (batch_id,)).fetchone()

    def list_batch_items(self, conn: sqlite3.Connection, batch_id: int) -> list[sqlite3.Row]:
        return conn.execute(
            "SELECT * FROM promotion_items WHERE batch_id = ?;", (batch_id,)
        ).fetchall()

    def bulk_insert_items(self, conn: sqlite3.Connection, rows: list[tuple[Any, ...]]) -> None:
        conn.executemany(
            """
            INSERT INTO promotion_items (
                batch_id, student_id, old_enrollment_id, new_enrollment_id,
                carry_forward_ledger_id, action, carry_forward_paise
            )
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            rows,
        )

    def rollback_batch_rows(self, conn: sqlite3.Connection, *, batch_id: int, items: list[sqlite3.Row]) -> None:
        ts = utc_now_iso()
        conn.execute(
            "UPDATE promotion_items SET new_enrollment_id = NULL, carry_forward_ledger_id = NULL WHERE batch_id = ?;",
            (batch_id,),
        )
        new_enr_ids = [(int(r["new_enrollment_id"]),) for r in items if r["new_enrollment_id"] is not None]
        cf_ids = [(int(r["carry_forward_ledger_id"]),) for r in items if r["carry_forward_ledger_id"] is not None]
        old_enr_ids = [(ts, int(r["old_enrollment_id"])) for r in items]
        grad_ids = [(ts, int(r["student_id"])) for r in items if r["action"] == "GRADUATED"]

        if new_enr_ids:
            conn.executemany("DELETE FROM enrollments WHERE id = ?;", new_enr_ids)
        if cf_ids:
            conn.executemany("DELETE FROM student_fee_ledgers WHERE id = ?;", cf_ids)
        if old_enr_ids:
            conn.executemany(
                "UPDATE enrollments SET status = 'ACTIVE', ended_on = NULL, updated_at = ? WHERE id = ?;",
                old_enr_ids,
            )
        if grad_ids:
            conn.executemany(
                "UPDATE students SET status = 'ACTIVE', updated_at = ? WHERE id = ?;",
                grad_ids,
            )
        conn.execute(
            "UPDATE promotion_batches SET status = 'ROLLED_BACK', rolled_back_at = ? WHERE id = ?;",
            (ts, batch_id),
        )

    def list_alumni(self, conn: sqlite3.Connection) -> list[Student]:
        rows = conn.execute(
            "SELECT * FROM students WHERE status = 'ALUMNI' AND deleted_at IS NULL ORDER BY full_name ASC;"
        ).fetchall()
        return [
            Student(
                id=int(r["id"]),
                admission_no=str(r["admission_no"]),
                first_name=str(r["first_name"]),
                last_name=str(r["last_name"]),
                full_name=str(r["full_name"]),
                dob=r["dob"],
                gender=str(r["gender"]),
                blood_group=str(r["blood_group"]),
                phone=str(r["phone"]),
                email=str(r["email"]),
                address=str(r["address"]),
                photo_rel_path=r["photo_rel_path"],
                status=str(r["status"]),
                admission_date=str(r["admission_date"]),
                created_at=str(r["created_at"]),
                updated_at=str(r["updated_at"]),
            )
            for r in rows
        ]
