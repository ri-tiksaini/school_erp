"""SQLite repository for immutable payments, reversals, refunds, and DayBook."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso
from models.payment import DayBook, Receipt, ReceiptAllocation


class PaymentRepository:
    """Manages append-only payment vouchers and head allocations."""

    def insert_payment(
        self,
        conn: sqlite3.Connection,
        *,
        receipt_no: str,
        student_id: int,
        academic_year_id: int,
        amount_paise: int,
        credit_delta_paise: int,
        mode: str,
        reference_no: str,
        entry_type: str,
        reversed_payment_id: int | None,
        reason: str | None,
        collected_by_user_id: int,
        collected_at: str | None = None,
    ) -> int:
        cur = conn.execute(
            """
            INSERT INTO payments (
                receipt_no, student_id, academic_year_id, amount_paise, credit_delta_paise,
                mode, reference_no, entry_type, reversed_payment_id, reason,
                collected_by_user_id, collected_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                receipt_no,
                student_id,
                academic_year_id,
                amount_paise,
                credit_delta_paise,
                mode,
                reference_no,
                entry_type,
                reversed_payment_id,
                reason,
                collected_by_user_id,
                collected_at or utc_now_iso(),
            ),
        )
        return int(cur.lastrowid)

    def insert_allocation(
        self, conn: sqlite3.Connection, *, payment_id: int, ledger_id: int, amount_paise: int
    ) -> None:
        conn.execute(
            """
            INSERT INTO payment_allocations (payment_id, ledger_id, amount_paise)
            VALUES (?, ?, ?);
            """,
            (payment_id, ledger_id, amount_paise),
        )

    def get_by_receipt_no(self, conn: sqlite3.Connection, receipt_no: str) -> Receipt | None:
        row = conn.execute("SELECT * FROM payments WHERE receipt_no = ?;", (receipt_no,)).fetchone()
        if row is None:
            return None
        return self._hydrate(conn, row)

    def get_by_id(self, conn: sqlite3.Connection, payment_id: int) -> Receipt | None:
        row = conn.execute("SELECT * FROM payments WHERE id = ?;", (payment_id,)).fetchone()
        if row is None:
            return None
        return self._hydrate(conn, row)

    def is_already_reversed(self, conn: sqlite3.Connection, payment_id: int) -> bool:
        row = conn.execute(
            "SELECT 1 FROM payments WHERE reversed_payment_id = ? LIMIT 1;",
            (payment_id,),
        ).fetchone()
        return row is not None

    def net_cash_collected_for_student(
        self, conn: sqlite3.Connection, *, student_id: int, academic_year_id: int
    ) -> int:
        """Sum PAYMENT + REVERSAL + REFUND cash flows (excluding internal CREDIT_APPLY)."""
        row = conn.execute(
            """
            SELECT COALESCE(SUM(amount_paise), 0) AS total
            FROM payments
            WHERE student_id = ?
              AND academic_year_id = ?
              AND entry_type IN ('PAYMENT', 'REVERSAL', 'REFUND');
            """,
            (student_id, academic_year_id),
        ).fetchone()
        return int(row["total"])

    def day_book(self, conn: sqlite3.Connection, target_date: str) -> DayBook:
        """Summarize net cash movements by payment mode for a YYYY-MM-DD date."""
        rows = conn.execute(
            """
            SELECT mode, SUM(amount_paise) AS net_paise, COUNT(*) AS cnt
            FROM payments
            WHERE substr(collected_at, 1, 10) = ?
              AND entry_type IN ('PAYMENT', 'REVERSAL', 'REFUND')
            GROUP BY mode;
            """,
            (target_date,),
        ).fetchall()
        by_mode = {str(r["mode"]): int(r["net_paise"]) for r in rows}
        total = sum(by_mode.values())
        count = sum(int(r["cnt"]) for r in rows)
        return DayBook(
            date=target_date,
            by_mode_paise=by_mode,
            total_net_paise=total,
            receipt_count=count,
        )

    def _hydrate(self, conn: sqlite3.Connection, row: sqlite3.Row) -> Receipt:
        alloc_rows = conn.execute(
            """
            SELECT pa.ledger_id, l.head_name, pa.amount_paise
            FROM payment_allocations pa
            JOIN student_fee_ledgers l ON l.id = pa.ledger_id
            WHERE pa.payment_id = ?
            ORDER BY pa.id ASC;
            """,
            (int(row["id"]),),
        ).fetchall()
        allocs = tuple(
            ReceiptAllocation(
                ledger_id=int(a["ledger_id"]),
                head_name=str(a["head_name"]),
                amount_paise=int(a["amount_paise"]),
            )
            for a in alloc_rows
        )
        return Receipt(
            id=int(row["id"]),
            receipt_no=str(row["receipt_no"]),
            student_id=int(row["student_id"]),
            academic_year_id=int(row["academic_year_id"]),
            amount_paise=int(row["amount_paise"]),
            credit_delta_paise=int(row["credit_delta_paise"]),
            mode=str(row["mode"]),
            reference_no=str(row["reference_no"]),
            entry_type=str(row["entry_type"]),
            reversed_payment_id=(
                int(row["reversed_payment_id"]) if row["reversed_payment_id"] is not None else None
            ),
            reason=row["reason"],
            collected_by_user_id=int(row["collected_by_user_id"]),
            collected_at=str(row["collected_at"]),
            allocations=allocs,
        )
