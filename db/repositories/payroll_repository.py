"""SQLite repository for staff leaves, salary structures, payroll runs, and immutable payslips."""

from __future__ import annotations

import sqlite3
from typing import Any

from db.repositories.base_repository import utc_now_iso
from models.payroll import LeaveRequest, PayrollRun, Payslip


def _row_to_payslip(r: sqlite3.Row) -> Payslip:
    return Payslip(
        id=int(r["id"]),
        payroll_run_id=int(r["payroll_run_id"]),
        month=str(r["month"]),
        staff_id=int(r["staff_id"]),
        employee_code=str(r["employee_code_snap"]),
        full_name=str(r["full_name_snap"]),
        department=str(r["department_snap"]),
        designation=str(r["designation_snap"]),
        basic_paise=int(r["basic_paise"]),
        allowances_paise=int(r["allowances_paise"]),
        gross_paise=int(r["gross_paise"]),
        fixed_deductions_paise=int(r["fixed_deductions_paise"]),
        unpaid_leave_days=int(r["unpaid_leave_days"]),
        lop_deduction_paise=int(r["lop_deduction_paise"]),
        net_paise=int(r["net_paise"]),
        created_at=str(r["created_at"]),
    )


class PayrollRepository:
    """Encapsulates all SQL queries for leave_requests, salary_structures, payroll_runs, and payslips."""

    def insert_leave(
        self,
        conn: sqlite3.Connection,
        *,
        staff_id: int,
        leave_type: str,
        start_date: str,
        end_date: str,
        days_count: int,
        is_paid: bool,
        reason: str,
    ) -> int:
        now = utc_now_iso()
        cur = conn.execute(
            """
            INSERT INTO leave_requests (
                staff_id, leave_type, start_date, end_date, days_count,
                is_paid, status, reason, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 'PENDING', ?, ?, ?);
            """,
            (staff_id, leave_type, start_date, end_date, days_count, 1 if is_paid else 0, reason, now, now),
        )
        return int(cur.lastrowid)

    def decide_leave(
        self, conn: sqlite3.Connection, *, request_id: int, status: str, reviewer_user_id: int
    ) -> None:
        conn.execute(
            """
            UPDATE leave_requests
            SET status = ?, reviewed_by_user_id = ?, updated_at = ?
            WHERE id = ?;
            """,
            (status, reviewer_user_id, utc_now_iso(), request_id),
        )

    def list_leaves(self, conn: sqlite3.Connection) -> list[LeaveRequest]:
        rows = conn.execute(
            """
            SELECT lr.*, st.full_name AS staff_name
            FROM leave_requests lr
            JOIN staff st ON st.id = lr.staff_id
            ORDER BY lr.id DESC;
            """
        ).fetchall()
        return [
            LeaveRequest(
                id=int(r["id"]),
                staff_id=int(r["staff_id"]),
                staff_name=str(r["staff_name"]),
                leave_type=str(r["leave_type"]),
                start_date=str(r["start_date"]),
                end_date=str(r["end_date"]),
                days_count=int(r["days_count"]),
                is_paid=bool(r["is_paid"]),
                status=str(r["status"]),
                reason=str(r["reason"]),
            )
            for r in rows
        ]

    def unpaid_leave_days_by_staff(self, conn: sqlite3.Connection, month: str) -> dict[int, int]:
        """Sum approved unpaid leave (LWP) days starting in the target YYYY-MM month."""
        rows = conn.execute(
            """
            SELECT staff_id, COALESCE(SUM(days_count), 0) AS days
            FROM leave_requests
            WHERE status = 'APPROVED'
              AND is_paid = 0
              AND substr(start_date, 1, 7) = ?
            GROUP BY staff_id;
            """,
            (month,),
        ).fetchall()
        return {int(r["staff_id"]): int(r["days"]) for r in rows}

    def upsert_salary(
        self,
        conn: sqlite3.Connection,
        *,
        staff_id: int,
        basic_paise: int,
        allowances_paise: int,
        deductions_paise: int,
    ) -> None:
        conn.execute(
            """
            INSERT INTO salary_structures (
                staff_id, basic_paise, allowances_paise, deductions_paise, updated_at
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(staff_id)
            DO UPDATE SET
                basic_paise = excluded.basic_paise,
                allowances_paise = excluded.allowances_paise,
                deductions_paise = excluded.deductions_paise,
                updated_at = excluded.updated_at;
            """,
            (staff_id, basic_paise, allowances_paise, deductions_paise, utc_now_iso()),
        )

    def active_staff_with_salaries(self, conn: sqlite3.Connection) -> list[sqlite3.Row]:
        return conn.execute(
            """
            SELECT st.id, st.employee_code, st.full_name, st.department, st.designation,
                   ss.basic_paise, ss.allowances_paise, ss.deductions_paise
            FROM staff st
            JOIN salary_structures ss ON ss.staff_id = st.id
            WHERE st.is_active = 1 AND st.deleted_at IS NULL
            ORDER BY st.id ASC;
            """
        ).fetchall()

    def insert_payroll_run(
        self,
        conn: sqlite3.Connection,
        *,
        month: str,
        staff_count: int,
        total_gross_paise: int,
        total_deductions_paise: int,
        total_net_paise: int,
        run_by_user_id: int,
    ) -> tuple[int, str]:
        now = utc_now_iso()
        cur = conn.execute(
            """
            INSERT INTO payroll_runs (
                month, staff_count, total_gross_paise, total_deductions_paise,
                total_net_paise, run_by_user_id, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (month, staff_count, total_gross_paise, total_deductions_paise, total_net_paise, run_by_user_id, now),
        )
        return int(cur.lastrowid), now

    def bulk_insert_payslips(self, conn: sqlite3.Connection, rows: list[tuple[Any, ...]]) -> None:
        conn.executemany(
            """
            INSERT INTO payslips (
                payroll_run_id, month, staff_id,
                employee_code_snap, full_name_snap, department_snap, designation_snap,
                basic_paise, allowances_paise, gross_paise,
                fixed_deductions_paise, unpaid_leave_days, lop_deduction_paise,
                net_paise, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            rows,
        )

    def list_payslips(self, conn: sqlite3.Connection, month: str) -> list[Payslip]:
        rows = conn.execute(
            "SELECT * FROM payslips WHERE month = ? ORDER BY employee_code_snap ASC;",
            (month,),
        ).fetchall()
        return [_row_to_payslip(r) for r in rows]

    def get_payslip(self, conn: sqlite3.Connection, *, month: str, staff_id: int) -> Payslip | None:
        row = conn.execute(
            "SELECT * FROM payslips WHERE month = ? AND staff_id = ?;",
            (month, staff_id),
        ).fetchone()
        return _row_to_payslip(row) if row is not None else None
    def delete_leave(self, conn: sqlite3.Connection, leave_id: int) -> bool:
        cur = conn.execute("DELETE FROM leave_requests WHERE id = ?;", (leave_id,))
        return cur.rowcount > 0
