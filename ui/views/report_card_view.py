"""Class rankings preview and batch ReportLab report-card PDF generator."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm
from services.academic_setup_service import AcademicSetupService
from services.exam_service import ExamService
from services.grading_service import GradingService
from ui.views.base_view import BaseView
from ui.widgets.data_table import DataTable
from ui.widgets.loading_overlay import LoadingOverlay
from ui.widgets.table_model import ColumnSpec
from workers.report_worker import generate_report_cards_batch
from workers.task_runner import TaskRunner


class ReportCardView(BaseView):
    """Displays computed class ranks/GPAs and generates batch ReportLab PDFs off the GUI thread."""

    view_title = "Report Cards & Class Ranks"
    breadcrumb = "Exams / Report Cards"
    required_perm = Perm.REPORT_CARD_GENERATE

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._academics = AcademicSetupService(ctx.db_factory, ctx.bus)
        self._exams = ExamService(ctx.db_factory, ctx.bus)
        self._grading = GradingService(ctx.db_factory)
        self._runner = TaskRunner(self)
        self._overlay = LoadingOverlay(self)

        batch_btn = QPushButton("Generate Batch PDFs (Worker)", self)
        batch_btn.clicked.connect(self._on_generate_batch)
        self.toolbar_layout.addWidget(batch_btn)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Exam:", self))
        self._exam_combo = QComboBox(self)
        controls.addWidget(self._exam_combo)

        controls.addWidget(QLabel("Section:", self))
        self._section_combo = QComboBox(self)
        controls.addWidget(self._section_combo)

        load_btn = QPushButton("Compute Ranks", self)
        load_btn.setProperty("secondary", True)
        load_btn.clicked.connect(self._on_compute)
        controls.addWidget(load_btn)
        controls.addStretch(1)
        self.content_layout.addLayout(controls)

        self._table = DataTable(
            (
                ColumnSpec("rank", "Rank", alignment="center"),
                ColumnSpec("admission_no", "Admission No"),
                ColumnSpec("student_name", "Student Name"),
                ColumnSpec("total", "Total", alignment="right"),
                ColumnSpec("percentage", "%", alignment="right"),
                ColumnSpec("gpa", "GPA", alignment="right"),
                ColumnSpec("grade", "Grade", alignment="center"),
            ),
            page_size=100,
            empty_title="Select an exam and section, then click Compute Ranks",
            parent=self,
        )
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        ay = self._academics.get_current_year()
        self._exam_combo.clear()
        if ay is not None:
            for e in self._exams.list_exams(ay.id):
                self._exam_combo.addItem(e.name, e.id)

        self._section_combo.clear()
        for sec in self._academics.list_sections():
            self._section_combo.addItem(sec.label, sec.id)

    def _on_compute(self) -> None:
        ay = self._academics.get_current_year()
        exam_id = self._exam_combo.currentData()
        sec_id = self._section_combo.currentData()
        if ay is None or exam_id is None or sec_id is None:
            self.message_bar.show_info("Select an exam and section first.")
            return
        ranks = self.run_service(
            self._grading.class_ranks,
            self._actor(),
            exam_id=int(exam_id),
            academic_year_id=ay.id,
            section_id=int(sec_id),
        )
        if ranks is None:
            return
        self._table.set_rows(
            [
                {
                    "rank": f"#{r.rank}",
                    "admission_no": r.admission_no,
                    "student_name": r.student_name,
                    "total": f"{r.total_obtained:.1f} / {r.total_max:.1f}",
                    "percentage": f"{r.percentage:.2f}%",
                    "gpa": f"{r.gpa:.2f}",
                    "grade": r.overall_grade,
                }
                for r in ranks
            ]
        )

    def _on_generate_batch(self) -> None:
        ay = self._academics.get_current_year()
        exam_id = self._exam_combo.currentData()
        sec_id = self._section_combo.currentData()
        if ay is None or exam_id is None or sec_id is None:
            self.message_bar.show_info("Select an exam and section first.")
            return
        out_dir = self.ctx.config.exports_dir / f"report_cards_exam_{exam_id}_sec_{sec_id}"
        self._overlay.show_loading("Generating batch report cards...")
        self._runner.run(
            generate_report_cards_batch,
            self.ctx.db_factory,
            self._actor(),
            exam_id=int(exam_id),
            academic_year_id=ay.id,
            section_id=int(sec_id),
            output_dir=out_dir,
            school_name=self.ctx.config.school_name,
            bus=self.ctx.bus,
            pass_progress=True,
            on_progress=self._overlay.update_progress,
            on_done=self._on_batch_done,
            on_error=self._on_batch_error,
        )

    def _on_batch_done(self, paths: list[Path]) -> None:
        self._overlay.hide_loading()
        folder = paths[0].parent if paths else self.ctx.config.exports_dir
        self.message_bar.show_success(f"Generated {len(paths)} report-card PDFs in {folder}")

    def _on_batch_error(self, exc: Exception) -> None:
        self._overlay.hide_loading()
        self.message_bar.show_error(f"Batch PDF export failed: {exc}")
