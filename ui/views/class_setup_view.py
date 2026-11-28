"""Academic setup view for managing academic years, classes, sections, and section rosters."""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.context import AppContext
from core.permissions import Perm
from services.academic_setup_service import AcademicSetupService
from services.enrollment_service import EnrollmentService
from ui.views.base_view import BaseView
from ui.widgets.confirm_dialog import confirm_action
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec


class ClassSetupView(BaseView):
    """Configures academic years, classes, sections, and inspects enrolled rosters."""

    view_title = "Academic Setup & Sections"
    breadcrumb = "Academics / Classes & Sections"
    required_perm = Perm.ACADEMIC_SETUP

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._academics = AcademicSetupService(ctx.db_factory, ctx.bus)
        self._enrollments = EnrollmentService(ctx.db_factory, ctx.bus)

        add_year_btn = QPushButton("+ Academic Year", self)
        add_class_btn = QPushButton("+ Add Class", self)
        add_class_btn.setProperty("secondary", True)
        add_sec_btn = QPushButton("+ Add Section", self)
        add_sec_btn.setProperty("secondary", True)

        add_year_btn.clicked.connect(self._on_add_year)
        add_class_btn.clicked.connect(self._on_add_class)
        add_sec_btn.clicked.connect(self._on_add_section)

        self.toolbar_layout.addWidget(add_year_btn)
        self.toolbar_layout.addWidget(add_class_btn)
        self.toolbar_layout.addWidget(add_sec_btn)
        del_sec_btn = QPushButton("Delete Selected Section", self)
        del_sec_btn.setProperty("danger", True)
        del_sec_btn.clicked.connect(self._on_delete_section)
        self.toolbar_layout.addWidget(del_sec_btn)

        year_row = QHBoxLayout()
        year_row.addWidget(QLabel("Active Academic Year:", self))
        self._year_combo = QComboBox(self)
        year_row.addWidget(self._year_combo)
        year_row.addStretch(1)
        self.content_layout.addLayout(year_row)

        sec_box = QGroupBox("Classes & Sections", self)
        sec_layout = QVBoxLayout(sec_box)
        self._sections_table = DataTable(
            (
                ColumnSpec("class_name", "Class"),
                ColumnSpec("name", "Section", alignment="center"),
                ColumnSpec("capacity", "Capacity", alignment="right"),
            ),
            page_size=50,
            search_placeholder="Filter classes or sections...",
            empty_title="No classes or sections configured yet",
            parent=sec_box,
        )
        sec_layout.addWidget(self._sections_table)
        self.content_layout.addWidget(sec_box, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        """Reload academic years and sections."""
        years = self._academics.list_academic_years()
        self._year_combo.clear()
        for y in years:
            label = f"{y.name} (Current)" if y.is_current else y.name
            self._year_combo.addItem(label, y.id)

        sections = self._academics.list_sections()
        self._sections_table.set_rows(
            [
                {
                    "id": s.id,
                    "class_name": s.class_name,
                    "name": s.name,
                    "capacity": s.capacity,
                }
                for s in sections
            ]
        )

    def _on_add_year(self) -> None:
        name, ok = QInputDialog.getText(
            self, "New Academic Year", "Enter academic year (e.g. 2026-27):"
        )
        if not ok or not name.strip():
            return
        year = name.strip()
        start_year = year[:4] if year[:4].isdigit() else "2026"
        end_year = str(int(start_year) + 1)
        created = self.run_service(
            self._academics.create_academic_year,
            self._actor(),
            name=year,
            start_date=f"{start_year}-04-01",
            end_date=f"{end_year}-03-31",
            is_current=True,
        )
        if created is not None:
            self.message_bar.show_success(f"Created academic year {created.name}.")
            self.refresh()

    def _on_add_class(self) -> None:
        name, ok = QInputDialog.getText(self, "New Class", "Class name (e.g. Class 1):")
        if not ok or not name.strip():
            return
        order, ok2 = QInputDialog.getInt(self, "Grade Order", "Numeric sort order (1-12):", 1, 1, 50)
        if not ok2:
            return
        created = self.run_service(
            self._academics.create_class, self._actor(), name=name, grade_order=order
        )
        if created is not None:
            self.message_bar.show_success(f"Created {created.name}.")
            self.refresh()

    def _on_add_section(self) -> None:
        classes = self._academics.list_classes()
        if not classes:
            self.message_bar.show_info("Create at least one class first.")
            return
        class_names = [c.name for c in classes]
        chosen, ok = QInputDialog.getItem(self, "Select Class", "Class:", class_names, 0, False)
        if not ok:
            return
        cls = next(c for c in classes if c.name == chosen)
        sec_name, ok2 = QInputDialog.getText(self, "Section Name", "Section (e.g. A, B, C):")
        if not ok2 or not sec_name.strip():
            return
        created = self.run_service(
            self._academics.create_section,
            self._actor(),
            class_id=cls.id,
            name=sec_name,
        )
        if created is not None:
            self.message_bar.show_success(f"Created section {created.label}.")
            self.refresh()

    def _on_delete_section(self) -> None:
        row = self._sections_table.selected_row()
        if not row:
            self.message_bar.show_info("Select a section row to delete.")
            return
        if not confirm_action(
            self,
            title="Delete Section",
            message=f"Delete section '{row.get('section', row.get('name', ''))}'?",
            confirm_label="Delete",
        ):
            return
        self.run_service(self._academics.delete_section, self._actor(), int(row["id"]))
        if not self.message_bar.isVisible():
            self.message_bar.show_success("Section deleted.")
            self.refresh()
