"""Exam list, subject configuration, and deletion screen."""

from __future__ import annotations

from PyQt6.QtWidgets import QInputDialog, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm
from services.academic_setup_service import AcademicSetupService
from services.exam_service import ExamService
from ui.views.base_view import BaseView
from ui.widgets.confirm_dialog import confirm_action
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec


class ExamListView(BaseView):
    view_title = "Exams"
    breadcrumb = "Academics / Exams"
    required_perm = Perm.EXAM_MANAGE

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._academics = AcademicSetupService(ctx.db_factory, ctx.bus)
        self._exams = ExamService(ctx.db_factory, ctx.bus)

        add_btn = QPushButton("+ Create Exam", self)
        add_btn.clicked.connect(self._on_create_exam)
        cfg_btn = QPushButton("Configure Subject", self)
        cfg_btn.setProperty("secondary", True)
        cfg_btn.clicked.connect(self._on_configure_subject)
        del_btn = QPushButton("Delete Selected", self)
        del_btn.setProperty("danger", True)
        del_btn.clicked.connect(self._on_delete_exam)

        self.toolbar_layout.addWidget(add_btn)
        self.toolbar_layout.addWidget(cfg_btn)
        self.toolbar_layout.addWidget(del_btn)

        self._table = DataTable(
            (
                ColumnSpec("name", "Exam Name"),
                ColumnSpec("term", "Term", alignment="center"),
                ColumnSpec("start_date", "Start Date"),
                ColumnSpec("end_date", "End Date"),
            ),
            page_size=50,
            empty_title="No exams created for the active academic year",
            parent=self,
        )
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        ay = self._academics.get_current_year()
        if ay is None:
            self._table.set_rows([])
            return
        exams = self.run_service(self._exams.list_exams, ay.id)
        if exams is None:
            return
        self._table.set_rows(
            [
                {
                    "id": e.id,
                    "name": e.name,
                    "term": e.term,
                    "start_date": e.start_date,
                    "end_date": e.end_date,
                }
                for e in exams
            ]
        )

    def _on_create_exam(self) -> None:
        ay = self._academics.get_current_year()
        if ay is None:
            self.message_bar.show_info("Create an academic year first.")
            return
        name, ok = QInputDialog.getText(self, "Create Exam", "Exam name (e.g. Half-Yearly 2026):")
        if not ok or not name.strip():
            return
        term, ok2 = QInputDialog.getItem(self, "Term", "Term:", ["Term 1", "Term 2", "Final", "Unit Test"], 0, False)
        if not ok2:
            return
        created = self.run_service(
            self._exams.create_exam, self._actor(), academic_year_id=ay.id, name=name, term=term
        )
        if created is not None:
            self.message_bar.show_success(f"Exam '{created.name}' created.")
            self.refresh()

    def _on_configure_subject(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select an exam first.")
            return
        classes = self.run_service(self._academics.list_classes)
        if not classes:
            self.message_bar.show_info("Add a class first in Classes & Sections.")
            return
        c_choices = [c.name for c in classes]
        c_pick, c_ok = QInputDialog.getItem(self, "Select Class", "Class:", c_choices, 0, False)
        if not c_ok:
            return
        cls = classes[c_choices.index(c_pick)]
        subjects = self.run_service(self._academics.list_subjects)
        if not subjects:
            self.message_bar.show_info("Add subjects in Subjects screen first.")
            return
        choices = [f"{s.code} — {s.name}" for s in subjects]
        chosen, ok = QInputDialog.getItem(self, "Configure Subject", "Subject:", choices, 0, False)
        if not ok:
            return
        subj = subjects[choices.index(chosen)]
        max_m, ok2 = QInputDialog.getInt(self, "Max Marks", "Maximum marks:", 100, 1, 500)
        if not ok2:
            return
        pass_m, ok3 = QInputDialog.getInt(self, "Pass Marks", "Passing marks:", 33, 0, max_m)
        if not ok3:
            return
        res = self.run_service(
            self._exams.configure_subject,
            self._actor(),
            exam_id=int(row["id"]),
            class_id=cls.id,
            subject_id=subj.id,
            max_theory=float(max_m),
            max_practical=0.0,
            pass_marks=float(pass_m),
        )
        if res is not None:
            self.message_bar.show_success(f"Configured {subj.name} ({max_m}/{pass_m}) for {row['name']}.")

    def _on_delete_exam(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select an exam to delete.")
            return
        if not confirm_action(
            self,
            title="Delete Exam",
            message=f"Delete exam '{row['name']}'?",
            confirm_label="Delete",
        ):
            return
        self.run_service(self._exams.delete_exam, self._actor(), int(row["id"]))
        if not self.message_bar.isVisible():
            self.message_bar.show_success("Exam deleted.")
            self.refresh()
