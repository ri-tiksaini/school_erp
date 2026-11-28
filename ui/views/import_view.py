"""Bulk CSV/Excel student import screen running on TaskRunner with LoadingOverlay."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QWidget,
)

from core.context import AppContext
from core.permissions import Perm
from core.result import ImportReport
from services.import_service import ImportService
from ui.views.base_view import BaseView
from ui.widgets.loading_overlay import LoadingOverlay
from workers.task_runner import TaskRunner


class ImportView(BaseView):
    """Imports thousands of students from .csv or .xlsx without blocking the GUI thread."""

    view_title = "Bulk Import (CSV / Excel)"
    breadcrumb = "People / Bulk Import"
    required_perm = Perm.DATA_IMPORT

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._importer = ImportService(ctx.db_factory, files_dir=ctx.config.files_dir, bus=ctx.bus)
        self._runner = TaskRunner(self)
        self._overlay = LoadingOverlay(self)

        hint = QLabel(
            "Expected columns: first_name, last_name, dob (YYYY-MM-DD), gender, "
            "blood_group, phone, email, address, admission_date (optional).",
            self,
        )
        hint.setWordWrap(True)
        self.content_layout.addWidget(hint)

        picker_row = QHBoxLayout()
        self._path_input = QLineEdit(self)
        self._path_input.setPlaceholderText("Select a .csv or .xlsx student file...")
        browse_btn = QPushButton("Browse...", self)
        browse_btn.setProperty("secondary", True)
        browse_btn.clicked.connect(self._on_browse)

        run_btn = QPushButton("Run Import", self)
        run_btn.clicked.connect(self._on_run_import)

        picker_row.addWidget(self._path_input, stretch=1)
        picker_row.addWidget(browse_btn)
        picker_row.addWidget(run_btn)
        self.content_layout.addLayout(picker_row)

        self._log_output = QTextEdit(self)
        self._log_output.setReadOnly(True)
        self._log_output.setPlaceholderText(
            "Import summary and any row validation errors will appear here."
        )
        self.content_layout.addWidget(self._log_output, stretch=1)

    def _on_browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Student File", "", "Spreadsheets (*.csv *.xlsx)"
        )
        if path:
            self._path_input.setText(path)

    def _on_run_import(self) -> None:
        raw_path = self._path_input.text().strip()
        if not raw_path:
            self.message_bar.show_error("Choose a .csv or .xlsx file first.")
            return

        actor = self.ctx.session.current_user() if self.ctx.session else None
        self._overlay.show_loading("Starting bulk import...")
        self._runner.run(
            self._importer.import_students_file,
            actor,
            Path(raw_path),
            pass_progress=True,
            on_progress=self._overlay.update_progress,
            on_done=self._on_done,
            on_error=self._on_error,
        )

    def _on_done(self, report: ImportReport) -> None:
        self._overlay.hide_loading()
        lines = [
            f"Total rows read: {report.total_rows:,}",
            f"Created: {report.created_count:,}",
            f"Failed: {report.failed_count:,}",
            f"Elapsed: {report.elapsed_seconds:.2f}s",
        ]
        if report.errors:
            lines.append("")
            lines.append("First validation errors:")
            lines.extend(report.errors)
        self._log_output.setPlainText("\n".join(lines))
        self.message_bar.show_success(
            f"Imported {report.created_count:,} students in {report.elapsed_seconds:.2f}s."
        )

    def _on_error(self, exc: Exception) -> None:
        self._overlay.hide_loading()
        self.message_bar.show_error(str(exc))
