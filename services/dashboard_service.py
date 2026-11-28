"""Live school KPI aggregation service for DashboardView."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from core.permissions import Perm, require, scope_filter
from db.engine import ConnectionFactory
from db.repositories.class_repository import ClassRepository
from db.repositories.report_repository import ReportRepository
from models.user import User


@dataclass(frozen=True, slots=True)
class DashboardSummary:
    active_students: int
    active_staff: int
    today_collection_paise: int
    total_due_paise: int
    open_loans: int
    low_stock_items: int
    class_strength: tuple[tuple[str, int], ...]


class DashboardService:
    """Fetches real-time KPI cards and class-strength chart data."""

    def __init__(self, db_factory: ConnectionFactory) -> None:
        self._db_factory = db_factory
        self._reports = ReportRepository()
        self._classes = ClassRepository()

    def summary(self, actor: User | None, *, today_iso: str | None = None) -> DashboardSummary:
        require(actor, Perm.DASHBOARD_VIEW)
        assert actor is not None
        day = today_iso or date.today().isoformat()
        scope_sql, scope_params = scope_filter(actor, alias="e")

        conn = self._db_factory.open()
        try:
            kpis = self._reports.dashboard_kpis(conn, today_iso=day)
            ay = self._classes.get_current_year(conn)
            strength: list[tuple[str, int]] = []
            if ay is not None:
                series = self._reports.class_strength_series(
                    conn, academic_year_id=ay.id, scope_sql=scope_sql, scope_params=scope_params
                )
                strength = [(item["section_label"], int(item["student_count"])) for item in series[:12]]
        finally:
            conn.close()

        return DashboardSummary(
            active_students=kpis["active_students"],
            active_staff=kpis["active_staff"],
            today_collection_paise=kpis["today_collection_paise"],
            total_due_paise=kpis["total_due_paise"],
            open_loans=kpis["open_loans"],
            low_stock_items=kpis["low_stock_items"],
            class_strength=tuple(strength),
        )
