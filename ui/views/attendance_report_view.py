"""Attendance defaulter list and monthly grid PDF export screen."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QWidget,
)

from core.context import AppContext
from core.permissions import Perm
from models.attendance import MonthlyAttendanceGrid
from printing.builders.attendance_sheet_pdf import build_attendance_grid_pdf
from services.academic_setup_service import AcademicSetupService
from services.attendance_service import AttendanceService
from ui.views.base_view import BaseView
from ui.widgets.data_table import DataTable
from ui.widgets.loading_overlay import LoadingOverlay
from ui.widgets.table_model import ColumnSpec
from workers.task_runner import TaskRunner


class AttendanceReportView(BaseView):
    """Displays monthly attendance defaulters and exports landscape ReportLab monthly registers."""

    view_title = "Attendance Reports & Defaulters"
    breadcrumb = "Attendance / Reports"
    required_perm = Perm.ATTENDANCE_VIEW

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._academics = AcademicSetupService(ctx.db_factory, ctx.bus)
        self._attendance = AttendanceService(ctx.db_factory, ctx.bus)
        self._runner = TaskRunner(self)
        self._overlay = LoadingOverlay(self)
        self._last_grid: MonthlyAttendanceGrid | None = None

        export_btn = QPushButton("Export Monthly Grid PDF", self)
        export_btn.clicked.connect(self._on_export_pdf)
        self.toolbar_layout.addWidget(export_btn)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Section:", self))
        self._section_combo = QComboBox(self)
        controls.addWidget(self._section_combo)

        controls.addWidget(QLabel("Month (YYYY-MM):", self))
        self._month_input = QLineEdit(date.today().strftime("%Y-%m"), self)
        self._month_input.setFixedWidth(95)
        controls.addWidget(self._month_input)

        controls.addWidget(QLabel("Threshold %:", self))
        self._threshold_spin = QSpinBox(self)
        self._threshold_spin.setRange(1, 100)
        self._threshold_spin.setValue(75)
        controls.addWidget(self._threshold_spin)

        run_btn = QPushButton("Run Report", self)
        run_btn.setProperty("secondary", True)
        run_btn.clicked.connect(self._on_run)
        controls.addWidget(run_btn)
        controls.addStretch(1)
        self.content_layout.addLayout(controls)

        self._table = DataTable(
            (
                ColumnSpec("roll_no", "Roll", alignment="center"),
                ColumnSpec("admission_no", "Admission No"),
                ColumnSpec("full_name", "Student Name"),
                ColumnSpec("attended", "Attended / Total", alignment="center"),
                ColumnSpec("percentage", "Attendance %", alignment="right"),
            ),
            page_size=50,
            search_placeholder="Filter defaulters...",
            empty_title="No attendance defaulters for this selection",
            parent=self,
        )
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        self._section_combo.clear()
        for sec in self._academics.list_sections():
            self._section_combo.addItem(sec.label, sec.id)

    def _on_run(self) -> None:
        ay = self._academics.get_current_year()
        sec_id = self._section_combo.currentData()
        if ay is None or sec_id is None:
            self.message_bar.show_info("Configure an academic year and section first.")
            return
        month = self._month_input.text().strip()
        threshold = float(self._threshold_spin.value())

        grid = self.run_service(
            self._attendance.monthly_grid,
            self._actor(),
            academic_year_id=ay.id,
            section_id=int(sec_id),
            month=month,
        )
        defaulters = self.run_service(
            self._attendance.defaulters,
            self._actor(),
            academic_year_id=ay.id,
            section_id=int(sec_id),
            threshold=threshold,
            month=month,
        )
        if grid is None or defaulters is None:
            return
        self._last_grid = grid
        self._table.set_rows(
            [
                {
                    "roll_no": d.roll_no or "",
                    "admission_no": d.admission_no,
                    "full_name": d.full_name,
                    "attended": f"{d.attended_days} / {d.total_days}",
                    "percentage": f"{d.percentage:.1f}%",
                }
                for d in defaulters
            ]
        )

    def _on_export_pdf(self) -> None:
        if self._last_grid is None:
            self.message_bar.show_info("Run the report first to load the monthly grid.")
            return
        out_path = self.ctx.config.exports_dir / f"attendance_{self._last_grid.section_label}_{self._last_grid.month}.pdf"
        user = self._actor()
        self._overlay.show_loading("Generating monthly attendance PDF...")
        self._runner.run(
            build_attendance_grid_pdf,
            out_path,
            school_name=self.ctx.config.school_name,
            grid=self._last_grid,
            generated_by=user.username if user else "",
            on_done=self._on_pdf_done,
            on_error=self._on_pdf_error,
        )

    def _on_pdf_done(self, pdf_path: Path) -> None:
        self._overlay.hide_loading()
        self.message_bar.show_success(f"Exported monthly attendance register: {pdf_path}")

    def _on_pdf_error(self, exc: Exception) -> None:
        self._overlay.hide_loading()
        self.message_bar.show_error(f"PDF export failed: {exc}")
