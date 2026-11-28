"""Subjects setup view with Add and Delete."""

from __future__ import annotations

from PyQt6.QtWidgets import QInputDialog, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm
from services.academic_setup_service import AcademicSetupService
from ui.views.base_view import BaseView
from ui.widgets.confirm_dialog import confirm_action
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec


class SubjectSetupView(BaseView):
    view_title = "Subjects"
    breadcrumb = "Academics / Subjects"
    required_perm = Perm.ACADEMIC_SETUP

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._svc = AcademicSetupService(ctx.db_factory, ctx.bus)

        add_btn = QPushButton("+ Add Subject", self)
        add_btn.clicked.connect(self._on_add_subject)
        del_btn = QPushButton("Delete Selected", self)
        del_btn.setProperty("danger", True)
        del_btn.clicked.connect(self._on_delete_subject)
        self.toolbar_layout.addWidget(add_btn)
        self.toolbar_layout.addWidget(del_btn)

        self._table = DataTable(
            (
                ColumnSpec("code", "Code"),
                ColumnSpec("name", "Subject Name"),
                ColumnSpec("type", "Type", alignment="center"),
            ),
            page_size=50,
            empty_title="No subjects configured",
            parent=self,
        )
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        subjects = self.run_service(self._svc.list_subjects)
        if subjects is None:
            return
        self._table.set_rows(
            [
                {
                    "id": s.id,
                    "code": s.code,
                    "name": s.name,
                    "type": "Optional" if s.is_elective else "Core",
                }
                for s in subjects
            ]
        )

    def _on_add_subject(self) -> None:
        code, ok = QInputDialog.getText(self, "New Subject", "Subject code (e.g. MATH):")
        if not ok or not code.strip():
            return
        name, ok2 = QInputDialog.getText(self, "New Subject", "Subject name (e.g. Mathematics):")
        if not ok2 or not name.strip():
            return
        created = self.run_service(self._svc.create_subject, self._actor(), code=code, name=name)
        if created is not None:
            self.message_bar.show_success(f"Subject '{created.name}' added.")
            self.refresh()

    def _on_delete_subject(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select a subject to delete.")
            return
        if not confirm_action(
            self,
            title="Delete Subject",
            message=f"Delete subject '{row['name']}' ({row['code']})?",
            confirm_label="Delete",
        ):
            return
        self.run_service(self._svc.delete_subject, self._actor(), int(row["id"]))
        if not self.message_bar.isVisible():
            self.message_bar.show_success("Subject deleted.")
            self.refresh()
