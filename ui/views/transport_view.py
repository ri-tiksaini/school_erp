"""Bus routes, stops, student assignments, and route deletion screen."""

from __future__ import annotations

from PyQt6.QtWidgets import QInputDialog, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm
from services.academic_setup_service import AcademicSetupService
from services.student_service import StudentService
from services.transport_service import TransportService
from ui.views.base_view import BaseView
from ui.widgets.confirm_dialog import confirm_action
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec


class TransportView(BaseView):
    view_title = "Transport & Bus Routes"
    breadcrumb = "Operations / Transport"
    required_perm = Perm.TRANSPORT_MANAGE

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._academics = AcademicSetupService(ctx.db_factory, ctx.bus)
        self._svc = TransportService(ctx.db_factory, ctx.bus)
        self._students = StudentService(ctx.db_factory, files_dir=ctx.config.files_dir, bus=ctx.bus)

        add_btn = QPushButton("+ Add Bus Route", self)
        add_btn.clicked.connect(self._on_add_route)
        stop_btn = QPushButton("+ Add Stop", self)
        stop_btn.setProperty("secondary", True)
        stop_btn.clicked.connect(self._on_add_stop)
        assign_btn = QPushButton("Assign Student", self)
        assign_btn.setProperty("secondary", True)
        assign_btn.clicked.connect(self._on_assign_student)
        del_btn = QPushButton("Delete Selected", self)
        del_btn.setProperty("danger", True)
        del_btn.clicked.connect(self._on_delete_route)

        for btn in (add_btn, stop_btn, assign_btn, del_btn):
            self.toolbar_layout.addWidget(btn)

        self._table = DataTable(
            (
                ColumnSpec("name", "Route Name"),
                ColumnSpec("vehicle_no", "Vehicle No"),
                ColumnSpec("driver_name", "Driver"),
                ColumnSpec("capacity", "Capacity", alignment="right"),
            ),
            page_size=50,
            empty_title="No bus routes configured",
            parent=self,
        )
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        routes = self.run_service(self._svc.list_routes, self._actor())
        if routes is None:
            return
        self._table.set_rows(
            [
                {
                    "id": r.id,
                    "name": r.name,
                    "vehicle_no": r.vehicle_no,
                    "driver_name": r.driver_name,
                    "capacity": r.capacity,
                }
                for r in routes
            ]
        )

    def _on_add_route(self) -> None:
        name, ok = QInputDialog.getText(self, "Add Bus Route", "Route name (e.g. Route 1 - North):")
        if not ok or not name.strip():
            return
        veh, ok2 = QInputDialog.getText(self, "Vehicle", "Vehicle registration number:")
        if not ok2:
            return
        driver, ok3 = QInputDialog.getText(self, "Driver", "Driver name:")
        if not ok3:
            return
        cap, ok4 = QInputDialog.getInt(self, "Capacity", "Seating capacity:", 40, 1, 120)
        if not ok4:
            return
        created = self.run_service(
            self._svc.create_route, self._actor(), route_code=name[:12].upper().replace(" ", "-"), name=name, vehicle_no=veh, driver_name=driver, capacity=cap
        )
        if created is not None:
            self.message_bar.show_success(f"Bus route '{created.name}' created.")
            self.refresh()

    def _on_add_stop(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select a bus route first.")
            return
        stop_name, ok = QInputDialog.getText(self, "Add Stop", f"Stop name on {row['name']}:")
        if not ok or not stop_name.strip():
            return
        pickup, ok2 = QInputDialog.getText(self, "Pickup Time", "Pickup time (e.g. 07:30):", text="07:30")
        if not ok2:
            return
        sid = self.run_service(
            self._svc.add_stop,
            self._actor(),
            route_id=int(row["id"]),
            stop_name=stop_name,
            pickup_time=pickup,
        )
        if sid is not None:
            self.message_bar.show_success(f"Stop '{stop_name}' added to {row['name']}.")

    def _on_assign_student(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select a bus route first.")
            return
        students = self.run_service(self._students.list_students, self._actor())
        if not students:
            self.message_bar.show_info("Admit a student first.")
            return
        choices = [f"{s.admission_no} — {s.full_name}" for s in students]
        chosen, ok = QInputDialog.getItem(self, "Assign Student", f"Assign to {row['name']}:", choices, 0, False)
        if not ok:
            return
        student = students[choices.index(chosen)]
        ay = self._academics.get_current_year()
        if ay is None:
            self.message_bar.show_info("Create an academic year first.")
            return
        aid = self.run_service(
            self._svc.assign_student,
            self._actor(),
            academic_year_id=ay.id,
            student_id=student.id,
            route_id=int(row["id"]),
        )
        if aid is not None:
            self.message_bar.show_success(f"Assigned {student.full_name} to {row['name']}.")

    def _on_delete_route(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select a bus route to delete.")
            return
        if not confirm_action(
            self,
            title="Delete Bus Route",
            message=f"Delete bus route '{row['name']}' and its stops?",
            confirm_label="Delete",
        ):
            return
        self.run_service(self._svc.delete_route, self._actor(), int(row["id"]))
        if not self.message_bar.isVisible():
            self.message_bar.show_success("Bus route deleted.")
            self.refresh()
