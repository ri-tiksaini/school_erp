"""Phase 2 exit-test screen: 5,000-row DataTable + FormBuilder + worker ReportLab PDF export."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PyQt6.QtWidgets import QGroupBox, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from core.context import AppContext
from core.permissions import Perm
from printing.builders.demo_roster_pdf import build_demo_roster_pdf
from ui.views.base_view import BaseView
from ui.widgets.confirm_dialog import confirm_action
from ui.widgets.data_table import DataTable
from ui.widgets.form_builder import FieldSpec, FormBuilder
from ui.widgets.loading_overlay import LoadingOverlay
from ui.widgets.photo_picker import PhotoPicker
from ui.widgets.table_model import ColumnSpec
from utils.money import format_inr
from workers.task_runner import TaskRunner

_FIRST_NAMES = ("Aarav", "Ananya", "Rohan", "Priya", "Kabir", "Meera", "Vivaan", "Diya")
_LAST_NAMES = ("Sharma", "Verma", "Gupta", "Singh", "Patel", "Nair", "Yadav", "Joshi")
_SECTIONS = ("A", "B", "C", "D")


def generate_demo_rows(count: int = 5000) -> list[dict[str, Any]]:
    """Generate deterministic fake student rows to benchmark sorting, pagination, and PDF export."""
    rows: list[dict[str, Any]] = []
    for i in range(1, count + 1):
        fname = _FIRST_NAMES[i % len(_FIRST_NAMES)]
        lname = _LAST_NAMES[(i // len(_FIRST_NAMES)) % len(_LAST_NAMES)]
        grade = (i % 12) + 1
        sec = _SECTIONS[i % len(_SECTIONS)]
        balance_paise = (i % 15) * 125000  # ₹ 0.00 to ₹ 17,500.00
        rows.append(
            {
                "admission_no": f"2026-{i:04d}",
                "full_name": f"{fname} {lname}",
                "class_section": f"Class {grade}-{sec}",
                "status": "Due" if balance_paise > 0 else "Paid",
                "balance_paise": balance_paise,
            }
        )
    return rows


class UIKitDemoView(BaseView):
    """Demonstrates 5,000-row smooth pagination/sorting and non-blocking ReportLab PDF export."""

    view_title = "UI Kit & PDF Demo (5,000 Rows)"
    breadcrumb = "Phase 2 / Verification Demo"
    required_perm = Perm.DASHBOARD_VIEW

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._runner = TaskRunner(self)
        self._overlay = LoadingOverlay(self)

        export_btn = QPushButton("Export First 250 to PDF (Worker)", self)
        export_btn.clicked.connect(self._on_export_pdf)
        test_form_btn = QPushButton("Validate Sample Form", self)
        test_form_btn.setProperty("secondary", True)
        test_form_btn.clicked.connect(self._on_validate_form)

        self.toolbar_layout.addWidget(test_form_btn)
        self.toolbar_layout.addWidget(export_btn)

        columns = (
            ColumnSpec("admission_no", "Admission No"),
            ColumnSpec("full_name", "Student Name"),
            ColumnSpec("class_section", "Class-Section"),
            ColumnSpec("status", "Fee Status", alignment="center"),
            ColumnSpec(
                "balance_paise",
                "Balance",
                formatter=lambda v: format_inr(int(v)),
                sort_key=lambda r: int(r["balance_paise"]),
                alignment="right",
            ),
        )
        self._table = DataTable(
            columns,
            page_size=50,
            search_placeholder="Filter 5,000 demo rows by admission no, name, class, or status...",
            parent=self,
        )
        self.content_layout.addWidget(self._table, stretch=1)

        # Compact widget showcase (FormBuilder + MoneyField + PhotoPicker)
        sample_box = QGroupBox("Reusable Widgets Preview (FormBuilder, MoneyField, PhotoPicker)", self)
        sample_layout = QHBoxLayout(sample_box)
        self._form = FormBuilder(
            [
                FieldSpec("student_name", "Sample Name", kind="text", required=True, placeholder="Aarav Sharma"),
                FieldSpec("tuition_fee", "Sample Fee", kind="money", required=True, default=450000),
            ],
            parent=sample_box,
        )
        self._photo = PhotoPicker(parent=sample_box)
        sample_layout.addWidget(self._form, stretch=1)
        sample_layout.addWidget(self._photo)
        self.content_layout.addWidget(sample_box)

        self._loaded = False

    def refresh(self) -> None:
        """Populate 5,000 rows once on first show."""
        if not self._loaded:
            self._table.set_rows(generate_demo_rows(5000))
            self._loaded = True

    def _on_validate_form(self) -> None:
        data = self.run_service(self._form.values)
        if data is not None:
            self.message_bar.show_success(
                f"Form valid: {data['student_name']} | Fee: {format_inr(int(data['tuition_fee']))}"
            )

    def _on_export_pdf(self) -> None:
        rows = self._table.filtered_rows()[:250]
        if not rows:
            self.message_bar.show_info("No rows available to export.")
            return

        if not confirm_action(
            self,
            title="Export PDF",
            message=f"Generate a ReportLab PDF with {len(rows)} rows in the background?",
            confirm_label="Export PDF",
        ):
            return

        output_path = self.ctx.config.exports_dir / "phase2_demo_roster.pdf"
        user = self.ctx.session.current_user() if self.ctx.session else None
        self._overlay.show_loading("Starting background PDF export...")

        self._runner.run(
            build_demo_roster_pdf,
            output_path,
            school_name=self.ctx.config.school_name,
            rows=rows,
            generated_by=user.username if user else "",
            pass_progress=True,
            on_progress=self._overlay.update_progress,
            on_done=self._on_export_done,
            on_error=self._on_export_error,
        )

    def _on_export_done(self, pdf_path: Path) -> None:
        self._overlay.hide_loading()
        self.message_bar.show_success(f"Exported PDF cleanly without blocking UI: {pdf_path}")

    def _on_export_error(self, exc: Exception) -> None:
        self._overlay.hide_loading()
        self.message_bar.show_error(f"PDF export failed: {exc}")
