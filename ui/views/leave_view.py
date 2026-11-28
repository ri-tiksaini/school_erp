"""Staff leave application, approval, rejection, and deletion screen."""

from __future__ import annotations

from datetime import date

from PyQt6.QtWidgets import QInputDialog, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm, can
from services.leave_service import LeaveService
from services.staff_service import StaffService
from ui.views.base_view import BaseView
from ui.widgets.confirm_dialog import confirm_action
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec


class LeaveView(BaseView):
    view_title = "Staff Leave Requests"
    breadcrumb = "Staff / Leave"
    required_perm = Perm.STAFF_VIEW

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._leave = LeaveService(ctx.db_factory, ctx.bus)
        self._staff = StaffService(ctx.db_factory, files_dir=ctx.config.files_dir, bus=ctx.bus)

        apply_btn = QPushButton("+ Apply Leave", self)
        apply_btn.clicked.connect(self._on_apply)
        self.toolbar_layout.addWidget(apply_btn)

        if can(self._actor(), Perm.STAFF_MANAGE):
            approve_btn = QPushButton("Approve", self)
            approve_btn.setProperty("secondary", True)
            approve_btn.clicked.connect(lambda: self._decide("APPROVED"))
            reject_btn = QPushButton("Reject", self)
            reject_btn.setProperty("secondary", True)
            reject_btn.clicked.connect(lambda: self._decide("REJECTED"))
            del_btn = QPushButton("Delete Selected", self)
            del_btn.setProperty("danger", True)
            del_btn.clicked.connect(self._on_delete)
            for b in (approve_btn, reject_btn, del_btn):
                self.toolbar_layout.addWidget(b)

        self._table = DataTable(
            (
                ColumnSpec("staff_id", "Staff ID", alignment="right"),
                ColumnSpec("leave_type", "Type", alignment="center"),
                ColumnSpec("start_date", "From"),
                ColumnSpec("end_date", "To"),
                ColumnSpec("days", "Days", alignment="right"),
                ColumnSpec("status", "Status", alignment="center"),
            ),
            page_size=50,
            empty_title="No staff leave requests",
            parent=self,
        )
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        rows = self.run_service(self._leave.list_requests, self._actor())
        if rows is None:
            return
        self._table.set_rows(
            [
                {
                    "id": r.id,
                    "staff_id": r.staff_id,
                    "leave_type": r.leave_type,
                    "start_date": r.start_date,
                    "end_date": r.end_date,
                    "days": r.days,
                    "status": r.status,
                }
                for r in rows
            ]
        )

    def _on_apply(self) -> None:
        staff_list = self.run_service(self._staff.list_staff, self._actor())
        if not staff_list:
            self.message_bar.show_info("Add a staff member first.")
            return
        choices = [f"{s.employee_code} — {s.full_name}" for s in staff_list]
        chosen, ok = QInputDialog.getItem(self, "Apply Leave", "Staff member:", choices, 0, False)
        if not ok:
            return
        st = staff_list[choices.index(chosen)]
        ltype, ok2 = QInputDialog.getItem(self, "Leave Type", "Type:", ["CL", "SL", "EL", "UNPAID"], 0, False)
        if not ok2:
            return
        today = date.today().isoformat()
        start_d, ok3 = QInputDialog.getText(self, "Start Date", "From (YYYY-MM-DD):", text=today)
        if not ok3:
            return
        end_d, ok4 = QInputDialog.getText(self, "End Date", "To (YYYY-MM-DD):", text=start_d)
        if not ok4:
            return
        req = self.run_service(
            self._leave.apply_leave,
            self._actor(),
            staff_id=st.id,
            leave_type=ltype,
            start_date=start_d,
            end_date=end_d,
            reason="Submitted via desktop UI",
        )
        if req is not None:
            self.message_bar.show_success("Leave request submitted.")
            self.refresh()

    def _decide(self, decision: str) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select a leave request first.")
            return
        self.run_service(self._leave.decide_leave, self._actor(), request_id=int(row["id"]), approve=(decision == "APPROVED"))
        if not self.message_bar.isVisible():
            self.message_bar.show_success(f"Leave request {decision.lower()}.")
            self.refresh()

    def _on_delete(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select a leave request to delete.")
            return
        if not confirm_action(
            self,
            title="Delete Leave Request",
            message=f"Delete {row['leave_type']} leave request ({row['start_date']} to {row['end_date']})?",
            confirm_label="Delete",
        ):
            return
        self.run_service(self._leave.delete_request, self._actor(), int(row["id"]))
        if not self.message_bar.isVisible():
            self.message_bar.show_success("Leave request deleted.")
            self.refresh()
