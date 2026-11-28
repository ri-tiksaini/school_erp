"""Parameterized built-in reports view with audited CSV and Excel (.xlsx) export."""

from __future__ import annotations

from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm, can
from services.export_service import ExportService
from services.report_service import ReportResult, ReportService
from ui.views.base_view import BaseView
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec


class ReportsView(BaseView):
    view_title = "Reports & Audited Exports"
    breadcrumb = "Analytics / Reports"
    required_perm = Perm.REPORT_VIEW

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._reports = ReportService(ctx.db_factory)
        self._exports = ExportService(ctx.db_factory, ctx.bus)
        self._last_result: ReportResult | None = None

        if can(self._actor(), Perm.DATA_EXPORT):
            csv_btn = QPushButton("Export CSV", self)
            csv_btn.setProperty("secondary", True)
            xlsx_btn = QPushButton("Export Excel (.xlsx)", self)
            csv_btn.clicked.connect(lambda: self._on_export("csv"))
            xlsx_btn.clicked.connect(lambda: self._on_export("xlsx"))
            self.toolbar_layout.addWidget(csv_btn)
            self.toolbar_layout.addWidget(xlsx_btn)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Report:", self))
        self._report_combo = QComboBox(self)
        for key, label in self._reports.list_reports():
            self._report_combo.addItem(label, key)
        run_btn = QPushButton("Run Report", self)
        run_btn.setProperty("secondary", True)
        run_btn.clicked.connect(self._on_run)
        controls.addWidget(self._report_combo, stretch=1)
        controls.addWidget(run_btn)
        self.content_layout.addLayout(controls)

        self._table_holder = QHBoxLayout()
        self._table: DataTable | None = None
        self.content_layout.addLayout(self._table_holder, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def _on_run(self) -> None:
        key = self._report_combo.currentData()
        if not key:
            return
        res = self.run_service(self._reports.run_report, self._actor(), str(key))
        if res is None:
            return
        self._last_result = res

        if self._table is not None:
            self._table_holder.removeWidget(self._table)
            self._table.deleteLater()

        cols = tuple(ColumnSpec(c, c.replace("_", " ").title()) for c in res.columns)
        self._table = DataTable(cols, page_size=50, empty_title="No rows for this report", parent=self)
        self._table.set_rows(res.rows)
        self._table_holder.addWidget(self._table)

    def _on_export(self, fmt: str) -> None:
        if self._last_result is None:
            self.message_bar.show_info("Run a report first.")
            return
        out = self.ctx.config.exports_dir / f"{self._last_result.key}.{fmt}"
        fn = self._exports.export_csv if fmt == "csv" else self._exports.export_xlsx
        saved = self.run_service(
            fn,
            self._actor(),
            report_key=self._last_result.key,
            columns=self._last_result.columns,
            rows=self._last_result.rows,
            output_path=out,
        )
        if saved is not None:
            self.message_bar.show_success(f"Exported {len(self._last_result.rows)} rows (audited) to {saved}")
