"""Live school executive dashboard displaying KPI StatCards and class-strength chart."""

from __future__ import annotations

from PyQt6.QtWidgets import QGridLayout, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm
from services.dashboard_service import DashboardService
from ui.views.base_view import BaseView
from ui.widgets.chart_widget import BarChartWidget
from ui.widgets.stat_card import StatCard
from utils.money import format_inr


class DashboardView(BaseView):
    view_title = "Dashboard"
    breadcrumb = "School ERP / Dashboard"
    required_perm = Perm.DASHBOARD_VIEW

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._dash = DashboardService(ctx.db_factory)

        refresh_btn = QPushButton("Refresh", self)
        refresh_btn.setProperty("secondary", True)
        refresh_btn.clicked.connect(self.refresh)
        self.toolbar_layout.addWidget(refresh_btn)

        grid = QGridLayout()
        grid.setSpacing(12)
        self._students_card = StatCard("Active Students", "0", "Enrolled learners", self)
        self._staff_card = StatCard("Active Staff", "0", "Teaching & admin", self)
        self._today_cash_card = StatCard("Today's Collection", "₹ 0.00", "Net cash/UPI/bank", self)
        self._due_card = StatCard("Total Outstanding Dues", "₹ 0.00", "All open ledgers", self)
        self._loans_card = StatCard("Open Library Loans", "0", "Books issued", self)
        self._stock_card = StatCard("Low Stock Alerts", "0", "Items <= min stock", self)

        cards = (
            self._students_card,
            self._staff_card,
            self._today_cash_card,
            self._due_card,
            self._loans_card,
            self._stock_card,
        )
        for idx, card in enumerate(cards):
            grid.addWidget(card, idx // 3, idx % 3)
        self.content_layout.addLayout(grid)

        self._chart = BarChartWidget(title="Active Strength by Section", parent=self)
        self.content_layout.addWidget(self._chart, stretch=1)

        # Auto-refresh on post-commit domain events
        ctx.bus.on("payment.created", lambda **_kw: self.refresh())
        ctx.bus.on("student.created", lambda **_kw: self.refresh())

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        summary = self.run_service(self._dash.summary, self._actor())
        if summary is None:
            return
        self._students_card.set_value(f"{summary.active_students:,}")
        self._staff_card.set_value(f"{summary.active_staff:,}")
        self._today_cash_card.set_value(format_inr(summary.today_collection_paise))
        self._due_card.set_value(format_inr(summary.total_due_paise))
        self._loans_card.set_value(f"{summary.open_loans:,}")
        self._stock_card.set_value(f"{summary.low_stock_items:,}")
        self._chart.set_data(summary.class_strength)
