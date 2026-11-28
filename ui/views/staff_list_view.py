"""Staff directory screen backed by DataTable and StaffService."""

from __future__ import annotations

from PyQt6.QtWidgets import QDialog, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from core.context import AppContext
from core.exceptions import AppError
from core.permissions import Perm, can
from models.staff import StaffCreate
from services.staff_service import StaffService
from ui.views.base_view import BaseView
from ui.widgets.confirm_dialog import confirm_action
from ui.views.staff_profile_view import StaffProfileDialog
from ui.widgets.data_table import DataTable
from ui.widgets.form_builder import FieldSpec, FormBuilder
from ui.widgets.message_bar import MessageBar
from ui.widgets.photo_picker import PhotoPicker
from ui.widgets.table_model import ColumnSpec


class _CreateStaffDialog(QDialog):
    """Modal dialog for onboarding a new staff member."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add Staff Member")
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        self.message_bar = MessageBar(self)
        layout.addWidget(self.message_bar)

        self._form = FormBuilder(
            [
                FieldSpec("full_name", "Full Name", required=True),
                FieldSpec("department", "Department", default="Academics"),
                FieldSpec("designation", "Designation", placeholder="Teacher, Accountant..."),
                FieldSpec("phone", "Phone"),
                FieldSpec("email", "Email"),
                FieldSpec("joining_date", "Joining Date", placeholder="YYYY-MM-DD"),
                FieldSpec("bank_details", "Bank Details (Encrypted)"),
            ],
            parent=self,
        )
        self._photo = PhotoPicker(parent=self)
        layout.addWidget(self._form)
        layout.addWidget(self._photo)

        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancel", self)
        cancel.setProperty("secondary", True)
        save = QPushButton("Save Staff", self)
        cancel.clicked.connect(self.reject)
        save.clicked.connect(self._on_save)
        row.addWidget(cancel)
        row.addWidget(save)
        layout.addLayout(row)
        self.payload: StaffCreate | None = None

    def _on_save(self) -> None:
        try:
            vals = self._form.values()
        except AppError as exc:
            self.message_bar.show_error(exc.message)
            return
        photo_path = str(self._photo.selected_path()) if self._photo.selected_path() else None
        self.payload = StaffCreate(
            full_name=str(vals["full_name"]),
            department=str(vals["department"] or "General"),
            designation=str(vals["designation"]),
            phone=str(vals["phone"]),
            email=str(vals["email"]),
            joining_date=str(vals["joining_date"]) or None,
            bank_details=str(vals["bank_details"]) or None,
            photo_source_path=photo_path,
        )
        self.accept()


class StaffListView(BaseView):
    """Directory view for managing school staff."""

    view_title = "Staff Directory"
    breadcrumb = "People / Staff"
    required_perm = Perm.STAFF_VIEW

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._staff = StaffService(ctx.db_factory, files_dir=ctx.config.files_dir, bus=ctx.bus)
        self._selected_id: int | None = None

        if can(self._actor(), Perm.STAFF_MANAGE):
            add_btn = QPushButton("+ Add Staff", self)
            add_btn.clicked.connect(self._on_add)
            self.toolbar_layout.addWidget(add_btn)

        open_btn = QPushButton("Open Profile", self)
        open_btn.setProperty("secondary", True)
        open_btn.clicked.connect(self._on_open_selected)
        self.toolbar_layout.addWidget(open_btn)

        columns = (
            ColumnSpec("employee_code", "Emp Code"),
            ColumnSpec("full_name", "Full Name"),
            ColumnSpec("department", "Department"),
            ColumnSpec("designation", "Designation"),
            ColumnSpec("phone", "Phone"),
            ColumnSpec("joining_date", "Joined"),
        )
        self._table = DataTable(
            columns,
            page_size=50,
            search_placeholder="Search staff by code, name, or department...",
            empty_title="No staff added yet",
            parent=self,
        )
        self._table.row_selected.connect(lambda r: setattr(self, "_selected_id", int(r["id"])))
        self._table.row_activated.connect(self._on_row_activated)
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        """Load active staff records into DataTable."""
        rows = self.run_service(self._staff.list_staff, self._actor())
        if rows is None:
            return
        self._table.set_rows(
            [
                {
                    "id": s.id,
                    "employee_code": s.employee_code,
                    "full_name": s.full_name,
                    "department": s.department,
                    "designation": s.designation or "—",
                    "phone": s.phone or "—",
                    "joining_date": s.joining_date,
                }
                for s in rows
            ]
        )

    def _on_add(self) -> None:
        dlg = _CreateStaffDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted or dlg.payload is None:
            return
        created = self.run_service(self._staff.create, self._actor(), dlg.payload)
        if created is not None:
            self.message_bar.show_success(f"Added {created.full_name} ({created.employee_code}).")
            self.refresh()

    def _on_row_activated(self, row: dict) -> None:
        self._selected_id = int(row["id"])
        self._on_open_selected()

    def _on_open_selected(self) -> None:
        if self._selected_id is None:
            self.message_bar.show_info("Select a staff row first.")
            return
        StaffProfileDialog(self.ctx, self._selected_id, staff_service=self._staff, parent=self).exec()

    def _on_deactivate_selected(self) -> None:
        row = self._selected_row or self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select a staff member first.")
            return
        if not confirm_action(
            self,
            title="Deactivate Staff",
            message=f"Deactivate staff member {row['full_name']} ({row['employee_code']})?",
            confirm_label="Deactivate",
        ):
            return
        self.run_service(self._staff.deactivate, self._actor(), int(row["id"]))
        if not self.message_bar.isVisible():
            self.message_bar.show_success("Staff member deactivated.")
            self.refresh()

    def _on_delete_selected(self) -> None:
        row = self._selected_row or self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select a staff member first.")
            return
        if not confirm_action(
            self,
            title="Delete Staff",
            message=f"Permanently delete staff member {row['full_name']} ({row['employee_code']})?",
            confirm_label="Delete",
        ):
            return
        self.run_service(self._staff.delete, self._actor(), int(row["id"]))
        if not self.message_bar.isVisible():
            self._selected_row = None
            self.message_bar.show_success("Staff member deleted.")
            self.refresh()
