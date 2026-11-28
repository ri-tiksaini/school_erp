"""SQLite analytical queries for Dashboard KPIs and parameterized built-in reports."""

from __future__ import annotations

import sqlite3
from typing import Any


class ReportRepository:
    """Encapsulates read-only SQL aggregations for dashboard KPIs and school reports."""

    def dashboard_kpis(self, conn: sqlite3.Connection, *, today_iso: str) -> dict[str, int]:
        active_students = int(
            conn.execute(
                "SELECT COUNT(*) FROM students WHERE deleted_at IS NULL AND status = 'ACTIVE';"
            ).fetchone()[0]
        )
        active_staff = int(
            conn.execute(
                "SELECT COUNT(*) FROM staff WHERE deleted_at IS NULL AND is_active = 1;"
            ).fetchone()[0]
        )
        today_collection = int(
            conn.execute(
                """
                SELECT COALESCE(SUM(amount_paise), 0)
                FROM payments
                WHERE substr(collected_at, 1, 10) = ?
                  AND entry_type IN ('PAYMENT', 'REVERSAL', 'REFUND');
                """,
                (today_iso,),
            ).fetchone()[0]
        )
        total_due = int(
            conn.execute(
                "SELECT COALESCE(SUM(billed_paise - concession_paise - paid_paise), 0) FROM student_fee_ledgers;"
            ).fetchone()[0]
        )
        open_loans = int(
            conn.execute("SELECT COUNT(*) FROM library_loans WHERE status = 'ISSUED';").fetchone()[0]
        )
        low_stock = int(
            conn.execute("SELECT COUNT(*) FROM inventory_items WHERE quantity <= min_stock;").fetchone()[0]
        )
        return {
            "active_students": active_students,
            "active_staff": active_staff,
            "today_collection_paise": today_collection,
            "total_due_paise": total_due,
            "open_loans": open_loans,
            "low_stock_items": low_stock,
        }

    def class_strength_series(
        self,
        conn: sqlite3.Connection,
        *,
        academic_year_id: int,
        scope_sql: str = "1 = 1",
        scope_params: list[int] | None = None,
    ) -> list[dict[str, Any]]:
        params: list[object] = [academic_year_id, *(scope_params or [])]
        rows = conn.execute(
            f"""
            SELECT c.name AS class_name, sec.name AS section_name, COUNT(e.id) AS student_count
            FROM enrollments e
            JOIN sections sec ON sec.id = e.section_id
            JOIN school_classes c ON c.id = sec.class_id
            WHERE e.academic_year_id = ?
              AND e.status = 'ACTIVE'
              AND ({scope_sql})
            GROUP BY c.id, sec.id
            ORDER BY c.grade_order ASC, sec.name ASC;
            """,
            params,
        ).fetchall()
        return [
            {
                "class_name": str(r["class_name"]),
                "section_name": str(r["section_name"]),
                "section_label": f"{r['class_name']}-{r['section_name']}",
                "student_count": int(r["student_count"]),
            }
            for r in rows
        ]

    def fee_defaulters_with_guardian(
        self, conn: sqlite3.Connection, *, academic_year_id: int, as_of_date: str
    ) -> list[dict[str, Any]]:
        rows = conn.execute(
            """
            SELECT
                s.admission_no,
                s.full_name AS student_name,
                COALESCE(c.name || '-' || sec.name, 'Unassigned') AS section_label,
                COALESCE(g.full_name, '—') AS guardian_name,
                COALESCE(g.phone, s.phone, '—') AS parent_phone,
                SUM(l.billed_paise - l.concession_paise - l.paid_paise) AS due_paise
            FROM student_fee_ledgers l
            JOIN students s ON s.id = l.student_id
            LEFT JOIN enrollments e
                ON e.student_id = s.id AND e.academic_year_id = l.academic_year_id AND e.status = 'ACTIVE'
            LEFT JOIN sections sec ON sec.id = e.section_id
            LEFT JOIN school_classes c ON c.id = sec.class_id
            LEFT JOIN student_guardians sg ON sg.student_id = s.id AND sg.is_primary = 1
            LEFT JOIN guardians g ON g.id = sg.guardian_id
            WHERE l.academic_year_id = ?
              AND l.due_date <= ?
              AND s.deleted_at IS NULL
            GROUP BY s.id
            HAVING due_paise > 0
            ORDER BY due_paise DESC, s.full_name ASC;
            """,
            (academic_year_id, as_of_date),
        ).fetchall()
        return [
            {
                "admission_no": str(r["admission_no"]),
                "student_name": str(r["student_name"]),
                "section_label": str(r["section_label"]),
                "guardian_name": str(r["guardian_name"]),
                "parent_phone": str(r["parent_phone"]),
                "due_paise": int(r["due_paise"]),
            }
            for r in rows
        ]

    def daily_collection_by_mode(self, conn: sqlite3.Connection, *, target_date: str) -> list[dict[str, Any]]:
        rows = conn.execute(
            """
            SELECT mode, COUNT(*) AS vouchers, SUM(amount_paise) AS net_paise
            FROM payments
            WHERE substr(collected_at, 1, 10) = ?
              AND entry_type IN ('PAYMENT', 'REVERSAL', 'REFUND')
            GROUP BY mode
            ORDER BY mode ASC;
            """,
            (target_date,),
        ).fetchall()
        return [
            {"mode": str(r["mode"]), "vouchers": int(r["vouchers"]), "net_paise": int(r["net_paise"])}
            for r in rows
        ]

    def library_overdue_loans(self, conn: sqlite3.Connection, *, as_of_date: str) -> list[dict[str, Any]]:
        rows = conn.execute(
            """
            SELECT b.accession_no, b.title, s.admission_no, s.full_name AS student_name,
                   l.issued_on, l.due_on
            FROM library_loans l
            JOIN library_books b ON b.id = l.book_id
            JOIN students s ON s.id = l.student_id
            WHERE l.status = 'ISSUED' AND l.due_on < ?
            ORDER BY l.due_on ASC;
            """,
            (as_of_date,),
        ).fetchall()
        return [dict(r) for r in rows]

    def transport_occupancy(self, conn: sqlite3.Connection, *, academic_year_id: int) -> list[dict[str, Any]]:
        rows = conn.execute(
            """
            SELECT r.route_code, r.name, r.vehicle_no, r.capacity,
                   COUNT(ta.id) AS assigned
            FROM transport_routes r
            LEFT JOIN transport_assignments ta
                ON ta.route_id = r.id AND ta.academic_year_id = ? AND ta.status = 'ACTIVE'
            GROUP BY r.id
            ORDER BY r.route_code ASC;
            """,
            (academic_year_id,),
        ).fetchall()
        return [
            {
                "route_code": str(r["route_code"]),
                "name": str(r["name"]),
                "vehicle_no": str(r["vehicle_no"]),
                "assigned": int(r["assigned"]),
                "capacity": int(r["capacity"]),
                "available": int(r["capacity"]) - int(r["assigned"]),
            }
            for r in rows
        ]

    def inventory_low_stock(self, conn: sqlite3.Connection) -> list[dict[str, Any]]:
        rows = conn.execute(
            """
            SELECT item_code, name, category, quantity, min_stock, unit
            FROM inventory_items
            WHERE quantity <= min_stock
            ORDER BY quantity ASC, name ASC;
            """
        ).fetchall()
        return [dict(r) for r in rows]
