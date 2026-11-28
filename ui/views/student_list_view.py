"""Student directory screen backed by DataTable and StudentService."""

from __future__ import annotations

from PyQt6.QtWidgets import QDialog, QInputDialog, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm, can
from models.student import StudentCreate, StudentUpdate
from services.student_service import StudentService
from ui.views.base_view import BaseView
from ui.views.student_form_view import StudentFormDialog
from ui.views.student_profile_view import StudentProfileDialog
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec


class StudentListView(BaseView):
    """Lists students with fast filter/pagination, admit/edit forms, and profile dialog."""

    view_title = "Students"
    breadcrumb = "People / Students"
    required_perm = Perm.STUDENT_VIEW

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._students = StudentService(ctx.db_factory, files_dir=ctx.config.files_dir, bus=ctx.bus)
        self._selected_id: int | None = None

        actor = self._actor()
        if can(actor, Perm.STUDENT_CREATE):
            add_btn = QPushButton("+ Admit Student", self)
            add_btn.clicked.connect(self._on_add)
            self.toolbar_layout.addWidget(add_btn)

        open_btn = QPushButton("Open Profile", self)
        open_btn.setProperty("secondary", True)
        open_btn.clicked.connect(self._on_open_selected)
        self.toolbar_layout.addWidget(open_btn)

        if can(actor, Perm.STUDENT_EDIT):
            edit_btn = QPushButton("Edit", self)
            edit_btn.setProperty("secondary", True)
            edit_btn.clicked.connect(self._on_edit_selected)
            self.toolbar_layout.addWidget(edit_btn)

        if can(actor, Perm.STUDENT_DEACTIVATE):
            deact_btn = QPushButton("Deactivate", self)
            deact_btn.setProperty("secondary", True)
            deact_btn.clicked.connect(self._on_deactivate_selected)
            self.toolbar_layout.addWidget(deact_btn)

        refresh_btn = QPushButton("Refresh", self)
        refresh_btn.setProperty("secondary", True)
        refresh_btn.clicked.connect(self.refresh)
        self.toolbar_layout.addWidget(refresh_btn)

        columns = (
            ColumnSpec("admission_no", "Admission No"),
            ColumnSpec("full_name", "Student Name"),
            ColumnSpec("dob", "DOB"),
            ColumnSpec("phone", "Phone"),
            ColumnSpec("status", "Status", alignment="center"),
            ColumnSpec("admission_date", "Admitted On"),
        )
        self._table = DataTable(
            columns,
            page_size=50,
            search_placeholder="Search students by admission no, name, or phone...",
            empty_title="No students admitted yet",
            parent=self,
        )
        self._table.row_selected.connect(self._on_row_selected)
        self._table.row_activated.connect(self._on_row_activated)
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        """Reload active students from StudentService into DataTable."""
        students = self.run_service(self._students.list_students, self._actor())
        if students is None:
            return
        self._table.set_rows(
            [
                {
                    "id": s.id,
                    "admission_no": s.admission_no,
                    "full_name": s.full_name,
                    "dob": s.dob or "—",
                    "phone": s.phone or "—",
                    "status": s.status,
                    "admission_date": s.admission_date,
                }
                for s in students
            ]
        )

    def _on_row_selected(self, row: dict) -> None:
        self._selected_id = int(row["id"])

    def _on_row_activated(self, row: dict) -> None:
        self._selected_id = int(row["id"])
        self._on_open_selected()

    def _on_add(self) -> None:
        dlg = StudentFormDialog(parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted or not isinstance(dlg.payload, StudentCreate):
            return
        created = self.run_service(self._students.create, self._actor(), dlg.payload)
        if created is not None:
            self.message_bar.show_success(
                f"Admitted {created.full_name} ({created.admission_no})."
            )
            self.refresh()

    def _on_open_selected(self) -> None:
        if self._selected_id is None:
            self.message_bar.show_info("Select a student row first.")
            return
        dlg = StudentProfileDialog(
            self.ctx, self._selected_id, student_service=self._students, parent=self
        )
        dlg.exec()

    def _on_edit_selected(self) -> None:
        if self._selected_id is None:
            self.message_bar.show_info("Select a student row first.")
            return
        profile = self.run_service(self._students.get, self._actor(), self._selected_id)
        if profile is None:
            return
        dlg = StudentFormDialog(student=profile.student, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted or not isinstance(dlg.payload, StudentUpdate):
            return
        updated = self.run_service(
            self._students.update, self._actor(), self._selected_id, dlg.payload
        )
        if updated is not None:
            self.message_bar.show_success(f"Updated {updated.full_name}.")
            self.refresh()

    def _on_deactivate_selected(self) -> None:
        if self._selected_id is None:
            self.message_bar.show_info("Select a student row first.")
            return
        reason, ok = QInputDialog.getText(
            self, "Deactivate Student", "Enter deactivation reason (audited):"
        )
        if not ok:
            return
        self.run_service(self._students.deactivate, self._actor(), self._selected_id, reason)
        if not self.message_bar.isVisible():
            self.message_bar.show_success("Student deactivated.")
            self.refresh()

    def _on_delete_selected(self) -> None:
        row = self._selected_row or self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select a student first.")
            return
        if not confirm_action(
            self,
            title="Delete Student",
            message=f"Permanently delete student {row['full_name']} ({row['admission_no']})? (Students with fee/attendance history should be deactivated instead.)",
            confirm_label="Delete",
        ):
            return
        self.run_service(self._students.delete, self._actor(), int(row["id"]))
        if not self.message_bar.isVisible():
            self._selected_row = None
            self.message_bar.show_success("Student deleted.")
            self.refresh()
