"""SQLite repository for fee structures, heads, ledgers, and credit balances."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso
from models.fee import FeeDefaulter, FeeHead, FeeLedgerRow, FeeStructure


class FeeRepository:
    """Encapsulates all SQL access for fee structures, student ledgers, and credits."""

    def insert_structure(
        self, conn: sqlite3.Connection, *, academic_year_id: int, class_id: int, name: str
    ) -> int:
        cur = conn.execute(
            """
            INSERT INTO fee_structures (academic_year_id, class_id, name, created_at)
            VALUES (?, ?, ?, ?);
            """,
            (academic_year_id, class_id, name, utc_now_iso()),
        )
        return int(cur.lastrowid)

    def insert_head(
        self,
        conn: sqlite3.Connection,
        *,
        structure_id: int,
        head_name: str,
        amount_paise: int,
        due_date: str,
        late_fee_per_day_paise: int,
        is_proratable: bool,
    ) -> int:
        cur = conn.execute(
            """
            INSERT INTO fee_heads (
                structure_id, head_name, amount_paise, due_date, late_fee_per_day_paise, is_proratable
            )
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (
                structure_id,
                head_name,
                amount_paise,
                due_date,
                late_fee_per_day_paise,
                1 if is_proratable else 0,
            ),
        )
        return int(cur.lastrowid)

    def get_structure(self, conn: sqlite3.Connection, structure_id: int) -> FeeStructure | None:
        row = conn.execute("SELECT * FROM fee_structures WHERE id = ?;", (structure_id,)).fetchone()
        if row is None:
            return None
        head_rows = conn.execute(
            "SELECT * FROM fee_heads WHERE structure_id = ? ORDER BY due_date ASC, id ASC;",
            (structure_id,),
        ).fetchall()
        heads = tuple(
            FeeHead(
                id=int(h["id"]),
                structure_id=int(h["structure_id"]),
                head_name=str(h["head_name"]),
                amount_paise=int(h["amount_paise"]),
                due_date=str(h["due_date"]),
                late_fee_per_day_paise=int(h["late_fee_per_day_paise"]),
                is_proratable=bool(h["is_proratable"]),
            )
            for h in head_rows
        )
        return FeeStructure(
            id=int(row["id"]),
            academic_year_id=int(row["academic_year_id"]),
            class_id=int(row["class_id"]),
            name=str(row["name"]),
            heads=heads,
        )

    def list_structures(self, conn: sqlite3.Connection, academic_year_id: int) -> list[FeeStructure]:
        rows = conn.execute(
            "SELECT id FROM fee_structures WHERE academic_year_id = ? ORDER BY class_id ASC, name ASC;",
            (academic_year_id,),
        ).fetchall()
        result: list[FeeStructure] = []
        for r in rows:
            s = self.get_structure(conn, int(r["id"]))
            if s is not None:
                result.append(s)
        return result

    def insert_ledger_row(
        self,
        conn: sqlite3.Connection,
        *,
        student_id: int,
        academic_year_id: int,
        head_id: int | None,
        head_name: str,
        due_date: str,
        billed_paise: int,
        concession_paise: int = 0,
        late_fee_per_day_paise: int = 0,
        is_proratable: bool = True,
    ) -> int:
        now = utc_now_iso()
        cur = conn.execute(
            """
            INSERT INTO student_fee_ledgers (
                student_id, academic_year_id, head_id, head_name, due_date,
                billed_paise, concession_paise, paid_paise,
                late_fee_per_day_paise, is_proratable, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?);
            """,
            (
                student_id,
                academic_year_id,
                head_id,
                head_name,
                due_date,
                billed_paise,
                concession_paise,
                late_fee_per_day_paise,
                1 if is_proratable else 0,
                now,
                now,
            ),
        )
        return int(cur.lastrowid)

    def list_ledger_rows(
        self, conn: sqlite3.Connection, *, student_id: int, academic_year_id: int
    ) -> list[FeeLedgerRow]:
        rows = conn.execute(
            """
            SELECT * FROM student_fee_ledgers
            WHERE student_id = ? AND academic_year_id = ?
            ORDER BY due_date ASC, id ASC;
            """,
            (student_id, academic_year_id),
        ).fetchall()
        return [
            FeeLedgerRow(
                id=int(r["id"]),
                student_id=int(r["student_id"]),
                academic_year_id=int(r["academic_year_id"]),
                head_id=int(r["head_id"]) if r["head_id"] is not None else None,
                head_name=str(r["head_name"]),
                due_date=str(r["due_date"]),
                billed_paise=int(r["billed_paise"]),
                concession_paise=int(r["concession_paise"]),
                paid_paise=int(r["paid_paise"]),
                late_fee_per_day_paise=int(r["late_fee_per_day_paise"]),
                is_proratable=bool(r["is_proratable"]),
                late_fee_applied_date=r["late_fee_applied_date"],
            )
            for r in rows
        ]

    def get_ledger_row(self, conn: sqlite3.Connection, ledger_id: int) -> FeeLedgerRow | None:
        r = conn.execute(
            "SELECT * FROM student_fee_ledgers WHERE id = ?;", (ledger_id,)
        ).fetchone()
        if r is None:
            return None
        return FeeLedgerRow(
            id=int(r["id"]),
            student_id=int(r["student_id"]),
            academic_year_id=int(r["academic_year_id"]),
            head_id=int(r["head_id"]) if r["head_id"] is not None else None,
            head_name=str(r["head_name"]),
            due_date=str(r["due_date"]),
            billed_paise=int(r["billed_paise"]),
            concession_paise=int(r["concession_paise"]),
            paid_paise=int(r["paid_paise"]),
            late_fee_per_day_paise=int(r["late_fee_per_day_paise"]),
            is_proratable=bool(r["is_proratable"]),
            late_fee_applied_date=r["late_fee_applied_date"],
        )

    def add_paid_paise(self, conn: sqlite3.Connection, ledger_id: int, delta_paise: int) -> None:
        conn.execute(
            """
            UPDATE student_fee_ledgers
            SET paid_paise = paid_paise + ?, updated_at = ?
            WHERE id = ?;
            """,
            (delta_paise, utc_now_iso(), ledger_id),
        )

    def add_concession_paise(self, conn: sqlite3.Connection, ledger_id: int, delta_paise: int) -> None:
        conn.execute(
            """
            UPDATE student_fee_ledgers
            SET concession_paise = concession_paise + ?, updated_at = ?
            WHERE id = ?;
            """,
            (delta_paise, utc_now_iso(), ledger_id),
        )

    def add_billed_paise(
        self,
        conn: sqlite3.Connection,
        ledger_id: int,
        delta_paise: int,
        *,
        late_fee_applied_date: str | None = None,
    ) -> None:
        if late_fee_applied_date is not None:
            conn.execute(
                """
                UPDATE student_fee_ledgers
                SET billed_paise = billed_paise + ?,
                    late_fee_applied_date = ?,
                    updated_at = ?
                WHERE id = ?;
                """,
                (delta_paise, late_fee_applied_date, utc_now_iso(), ledger_id),
            )
        else:
            conn.execute(
                """
                UPDATE student_fee_ledgers
                SET billed_paise = billed_paise + ?, updated_at = ?
                WHERE id = ?;
                """,
                (delta_paise, utc_now_iso(), ledger_id),
            )

    def get_credit_balance(self, conn: sqlite3.Connection, student_id: int) -> int:
        row = conn.execute(
            "SELECT credit_paise FROM student_credit_balances WHERE student_id = ?;",
            (student_id,),
        ).fetchone()
        return int(row["credit_paise"]) if row is not None else 0

    def adjust_credit_balance(self, conn: sqlite3.Connection, student_id: int, delta_paise: int) -> int:
        now = utc_now_iso()
        conn.execute(
            """
            INSERT INTO student_credit_balances (student_id, credit_paise, updated_at)
            VALUES (?, 0, ?)
            ON CONFLICT(student_id) DO NOTHING;
            """,
            (student_id, now),
        )
        conn.execute(
            """
            UPDATE student_credit_balances
            SET credit_paise = credit_paise + ?, updated_at = ?
            WHERE student_id = ?;
            """,
            (delta_paise, now, student_id),
        )
        return self.get_credit_balance(conn, student_id)

    def list_overdue_ledgers(self, conn: sqlite3.Connection, as_of_date: str) -> list[FeeLedgerRow]:
        rows = conn.execute(
            """
            SELECT * FROM student_fee_ledgers
            WHERE due_date < ?
              AND late_fee_per_day_paise > 0
              AND (billed_paise - concession_paise - paid_paise) > 0
              AND (late_fee_applied_date IS NULL OR late_fee_applied_date < ?);
            """,
            (as_of_date, as_of_date),
        ).fetchall()
        return [
            FeeLedgerRow(
                id=int(r["id"]),
                student_id=int(r["student_id"]),
                academic_year_id=int(r["academic_year_id"]),
                head_id=int(r["head_id"]) if r["head_id"] is not None else None,
                head_name=str(r["head_name"]),
                due_date=str(r["due_date"]),
                billed_paise=int(r["billed_paise"]),
                concession_paise=int(r["concession_paise"]),
                paid_paise=int(r["paid_paise"]),
                late_fee_per_day_paise=int(r["late_fee_per_day_paise"]),
                is_proratable=bool(r["is_proratable"]),
                late_fee_applied_date=r["late_fee_applied_date"],
            )
            for r in rows
        ]

    def list_defaulters(
        self,
        conn: sqlite3.Connection,
        *,
        academic_year_id: int,
        min_balance_paise: int,
        as_of_date: str,
        class_id: int | None = None,
    ) -> list[FeeDefaulter]:
        params: list[object] = [academic_year_id, as_of_date]
        class_clause = ""
        if class_id is not None:
            class_clause = "AND sec.class_id = ?"
            params.append(class_id)
        params.append(min_balance_paise)

        rows = conn.execute(
            f"""
            SELECT
                s.id AS student_id,
                s.admission_no,
                s.full_name,
                COALESCE(c.name || '-' || sec.name, 'Unassigned') AS section_label,
                SUM(l.billed_paise - l.concession_paise - l.paid_paise) AS due_paise
            FROM student_fee_ledgers l
            JOIN students s ON s.id = l.student_id
            LEFT JOIN enrollments e
                ON e.student_id = s.id AND e.academic_year_id = l.academic_year_id AND e.status = 'ACTIVE'
            LEFT JOIN sections sec ON sec.id = e.section_id
            LEFT JOIN school_classes c ON c.id = sec.class_id
            WHERE l.academic_year_id = ?
              AND l.due_date <= ?
              AND s.deleted_at IS NULL
              {class_clause}
            GROUP BY s.id
            HAVING due_paise >= ?
            ORDER BY due_paise DESC, s.full_name ASC;
            """,
            params,
        ).fetchall()
        return [
            FeeDefaulter(
                student_id=int(r["student_id"]),
                admission_no=str(r["admission_no"]),
                full_name=str(r["full_name"]),
                section_label=str(r["section_label"]),
                due_paise=int(r["due_paise"]),
            )
            for r in rows
        ]
    def delete_structure(self, conn: sqlite3.Connection, structure_id: int) -> bool:
        conn.execute("DELETE FROM fee_heads WHERE structure_id = ?;", (structure_id,))
        cur = conn.execute("DELETE FROM fee_structures WHERE id = ?;", (structure_id,))
        return cur.rowcount > 0
