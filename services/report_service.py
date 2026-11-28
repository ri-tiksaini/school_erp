"""Parameterized built-in school reports with mandatory RBAC and teacher scope_filter."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from core.exceptions import ValidationError
from core.permissions import Perm, require, scope_filter
from db.engine import ConnectionFactory
from db.repositories.class_repository import ClassRepository
from db.repositories.report_repository import ReportRepository
from models.user import User
from utils.money import format_inr


@dataclass(frozen=True, slots=True)
class ReportResult:
    key: str
    title: str
    columns: tuple[str, ...]
    rows: tuple[dict[str, Any], ...]


BUILT_IN_REPORTS: tuple[tuple[str, str], ...] = (
    ("student_strength_by_class", "Class & Section Student Strength"),
    ("fee_defaulters_with_guardian_phone", "Class-wise Fee Defaulters with Parent Phone"),
    ("daily_fee_collection_by_mode", "Daily Fee Collection by Mode"),
    ("library_overdue_loans", "Library Overdue Books"),
    ("transport_route_occupancy", "Transport Route Occupancy"),
    ("inventory_low_stock", "Inventory Low Stock Alert"),
)


class ReportService:
    """Runs built-in parameterized reports enforcing Perm.REPORT_VIEW and teacher section scoping."""

    def __init__(self, db_factory: ConnectionFactory) -> None:
        self._db_factory = db_factory
        self._reports = ReportRepository()
        self._classes = ClassRepository()

    def list_reports(self) -> tuple[tuple[str, str], ...]:
        return BUILT_IN_REPORTS

    def run_report(
        self,
        actor: User | None,
        report_key: str,
        *,
        academic_year_id: int | None = None,
        as_of_date: str | None = None,
    ) -> ReportResult:
        require(actor, Perm.REPORT_VIEW)
        assert actor is not None
        day = as_of_date or date.today().isoformat()
        scope_sql, scope_params = scope_filter(actor, alias="e")

        conn = self._db_factory.open()
        try:
            ay_id = academic_year_id
            if ay_id is None:
                ay = self._classes.get_current_year(conn)
                ay_id = ay.id if ay is not None else 0

            if report_key == "student_strength_by_class":
                rows = self._reports.class_strength_series(
                    conn, academic_year_id=ay_id, scope_sql=scope_sql, scope_params=scope_params
                )
                return ReportResult(
                    key=report_key,
                    title="Class & Section Student Strength",
                    columns=("class_name", "section_name", "student_count"),
                    rows=tuple(rows),
                )

            if report_key == "fee_defaulters_with_guardian_phone":
                raw = self._reports.fee_defaulters_with_guardian(
                    conn, academic_year_id=ay_id, as_of_date=day
                )
                rows = [
                    {**r, "due_formatted": format_inr(int(r["due_paise"]))}
                    for r in raw
                ]
                return ReportResult(
                    key=report_key,
                    title="Class-wise Fee Defaulters with Parent Phone",
                    columns=("admission_no", "student_name", "section_label", "guardian_name", "parent_phone", "due_formatted"),
                    rows=tuple(rows),
                )

            if report_key == "daily_fee_collection_by_mode":
                raw = self._reports.daily_collection_by_mode(conn, target_date=day)
                rows = [{**r, "net_formatted": format_inr(int(r["net_paise"]))} for r in raw]
                return ReportResult(
                    key=report_key,
                    title=f"Daily Fee Collection ({day})",
                    columns=("mode", "vouchers", "net_formatted"),
                    rows=tuple(rows),
                )

            if report_key == "library_overdue_loans":
                rows = self._reports.library_overdue_loans(conn, as_of_date=day)
                return ReportResult(
                    key=report_key,
                    title="Library Overdue Books",
                    columns=("accession_no", "title", "admission_no", "student_name", "issued_on", "due_on"),
                    rows=tuple(rows),
                )

            if report_key == "transport_route_occupancy":
                rows = self._reports.transport_occupancy(conn, academic_year_id=ay_id)
                return ReportResult(
                    key=report_key,
                    title="Transport Route Occupancy",
                    columns=("route_code", "name", "vehicle_no", "assigned", "capacity", "available"),
                    rows=tuple(rows),
                )

            if report_key == "inventory_low_stock":
                rows = self._reports.inventory_low_stock(conn)
                return ReportResult(
                    key=report_key,
                    title="Inventory Low Stock Alert",
                    columns=("item_code", "name", "category", "quantity", "min_stock", "unit"),
                    rows=tuple(rows),
                )

            raise ValidationError(f"Unknown report key: {report_key!r}")
        finally:
            conn.close()
