"""Encrypted student medical and incident log screen with full Add and Delete support."""

from __future__ import annotations

from PyQt6.QtWidgets import QInputDialog, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm, can
from services.health_service import HealthService
from services.student_service import StudentService
from ui.views.base_view import BaseView
from ui.widgets.confirm_dialog import confirm_action
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec


class HealthView(BaseView):
    view_title = "Student Health & Incidents"
    breadcrumb = "Communication / Health"
    required_perm = Perm.STUDENT_VIEW

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._health = HealthService(ctx.db_factory, bus=ctx.bus)
        self._students = StudentService(ctx.db_factory, files_dir=ctx.config.files_dir, bus=ctx.bus)

        if can(self._actor(), Perm.STUDENT_EDIT):
            add_btn = QPushButton("+ Log Health / Incident", self)
            add_btn.clicked.connect(self._on_add)
            self.toolbar_layout.addWidget(add_btn)

            del_btn = QPushButton("Delete Selected", self)
            del_btn.setProperty("danger", True)
            del_btn.clicked.connect(self._on_delete)
            self.toolbar_layout.addWidget(del_btn)

        refresh_btn = QPushButton("Refresh", self)
        refresh_btn.setProperty("secondary", True)
        refresh_btn.clicked.connect(self.refresh)
        self.toolbar_layout.addWidget(refresh_btn)

        self._table = DataTable(
            (
                ColumnSpec("recorded_at", "Date"),
                ColumnSpec("admission_no", "Admission No"),
                ColumnSpec("student_name", "Student"),
                ColumnSpec("record_type", "Type", alignment="center"),
                ColumnSpec("summary", "Details (Encrypted at Rest)"),
            ),
            page_size=50,
            empty_title="No health or incident records logged",
            parent=self,
        )
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        rows = self.run_service(self._health.list_all, self._actor())
        if rows is None:
            return
        self._table.set_rows(rows)

    def _on_add(self) -> None:
        students = self.run_service(self._students.list_students, self._actor())
        if not students:
            self.message_bar.show_info("Admit a student first before logging a health record.")
            return
        choices = [f"{s.admission_no} — {s.full_name} (ID {s.id})" for s in students]
        chosen, ok = QInputDialog.getItem(self, "Select Student", "Student:", choices, 0, False)
        if not ok:
            return
        student = students[choices.index(chosen)]
        rec_type, ok2 = QInputDialog.getItem(
            self, "Record Type", "Category:", ["CHECKUP", "INCIDENT", "VACCINATION", "ALLERGY"], 0, False
        )
        if not ok2:
            return
        summary, ok3 = QInputDialog.getText(self, "Health / Incident Summary", "Details (stored encrypted):")
        if not ok3 or not summary.strip():
            return
        rid = self.run_service(
            self._health.add_record,
            self._actor(),
            student_id=student.id,
            record_type=rec_type,
            summary=summary.strip(),
        )
        if rid is not None:
            self.message_bar.show_success("Encrypted health record saved.")
            self.refresh()

    def _on_delete(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select a health record to delete.")
            return
        if not confirm_action(
            self,
            title="Delete Health Record",
            message=f"Permanently delete {row['record_type']} record for {row['student_name']}?",
            confirm_label="Delete",
        ):
            return
        self.run_service(self._health.delete_record, self._actor(), int(row["id"]))
        if not self.message_bar.isVisible():
            self.message_bar.show_success("Health record deleted.")
            self.refresh()
