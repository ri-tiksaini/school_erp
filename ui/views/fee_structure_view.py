"""Fee structure creation, student assignment, and deletion view."""

from __future__ import annotations

from PyQt6.QtWidgets import QInputDialog, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm
from models.fee import FeeHeadInput
from services.academic_setup_service import AcademicSetupService
from services.fee_service import FeeService
from services.student_service import StudentService
from ui.views.base_view import BaseView
from ui.widgets.confirm_dialog import confirm_action
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec
from utils.money import format_inr


class FeeStructureView(BaseView):
    view_title = "Fee Structures"
    breadcrumb = "Finance / Fee Structures"
    required_perm = Perm.FEE_STRUCTURE_MANAGE

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._academics = AcademicSetupService(ctx.db_factory, ctx.bus)
        self._fees = FeeService(ctx.db_factory, ctx.bus)
        self._students = StudentService(ctx.db_factory, files_dir=ctx.config.files_dir, bus=ctx.bus)

        add_btn = QPushButton("+ Create Fee Structure", self)
        add_btn.clicked.connect(self._on_create)
        assign_btn = QPushButton("Assign to Student", self)
        assign_btn.setProperty("secondary", True)
        assign_btn.clicked.connect(self._on_assign)
        del_btn = QPushButton("Delete Selected", self)
        del_btn.setProperty("danger", True)
        del_btn.clicked.connect(self._on_delete)
        self.toolbar_layout.addWidget(add_btn)
        self.toolbar_layout.addWidget(assign_btn)
        self.toolbar_layout.addWidget(del_btn)

        self._table = DataTable(
            (
                ColumnSpec("name", "Structure Name"),
                ColumnSpec("heads_count", "Heads", alignment="right"),
                ColumnSpec("total", "Total Amount", alignment="right"),
            ),
            page_size=50,
            empty_title="No fee structures configured for active year",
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
        structs = self.run_service(self._fees.list_structures, ay.id)
        if structs is None:
            return
        self._table.set_rows(
            [
                {
                    "id": s.id,
                    "name": s.name,
                    "heads_count": len(s.heads),
                    "total": format_inr(s.total_paise),
                }
                for s in structs
            ]
        )

    def _on_create(self) -> None:
        ay = self._academics.get_current_year()
        if ay is None:
            self.message_bar.show_info("Create an academic year first.")
            return
        classes = self.run_service(self._academics.list_classes)
        if not classes:
            self.message_bar.show_info("Create a class first in Classes & Sections.")
            return
        c_choices = [c.name for c in classes]
        chosen, ok = QInputDialog.getItem(self, "Select Class", "Class:", c_choices, 0, False)
        if not ok:
            return
        cls = classes[c_choices.index(chosen)]
        name, ok2 = QInputDialog.getText(self, "Fee Structure", "Structure name:", text=f"{cls.name} Annual Fees")
        if not ok2 or not name.strip():
            return
        tuition, ok3 = QInputDialog.getInt(self, "Tuition Fee", "Tuition fee amount (INR):", 12000, 1, 1000000)
        if not ok3:
            return
        created = self.run_service(
            self._fees.build_structure,
            self._actor(),
            academic_year_id=ay.id,
            class_id=cls.id,
            name=name,
            components=[FeeHeadInput(head_name="Tuition Fee", amount_paise=tuition * 100, due_date=ay.start_date)],
        )
        if created is not None:
            self.message_bar.show_success(f"Fee structure '{created.name}' created.")
            self.refresh()

    def _on_assign(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select a fee structure first.")
            return
        ay = self._academics.get_current_year()
        if ay is None:
            return
        students = self.run_service(self._students.list_students, self._actor())
        if not students:
            self.message_bar.show_info("Admit a student first.")
            return
        choices = [f"{s.admission_no} — {s.full_name}" for s in students]
        chosen, ok = QInputDialog.getItem(self, "Assign Fee Structure", f"Assign '{row['name']}' to:", choices, 0, False)
        if not ok:
            return
        student = students[choices.index(chosen)]
        rows = self.run_service(
            self._fees.assign_to_student,
            self._actor(),
            student_id=student.id,
            structure_id=int(row["id"]),
        )
        if rows is not None:
            self.message_bar.show_success(f"Assigned fee structure to {student.full_name}.")

    def _on_delete(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select a fee structure to delete.")
            return
        if not confirm_action(
            self,
            title="Delete Fee Structure",
            message=f"Delete fee structure '{row['name']}'?",
            confirm_label="Delete",
        ):
            return
        self.run_service(self._fees.delete_structure, self._actor(), int(row["id"]))
        if not self.message_bar.isVisible():
            self.message_bar.show_success("Fee structure deleted.")
            self.refresh()
