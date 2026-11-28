"""Monthly payroll execution and historical payslip PDF printing screen."""

from __future__ import annotations

from datetime import date

from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm
from models.payroll import Payslip
from printing.builders.payslip_pdf import build_payslip_pdf
from services.payroll_service import PayrollService
from ui.views.base_view import BaseView
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec
from utils.money import format_inr


class PayrollView(BaseView):
    """Runs monthly staff payroll and reprints immutable historical payslip PDFs."""

    view_title = "Payroll & Payslips"
    breadcrumb = "HR / Payroll"
    required_perm = Perm.PAYROLL_RUN

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._payroll = PayrollService(ctx.db_factory, ctx.bus)
        self._slips_by_id: dict[int, Payslip] = {}
        self._selected_slip_id: int | None = None

        run_btn = QPushButton("Run Monthly Payroll", self)
        print_btn = QPushButton("Print Selected Payslip PDF", self)
        print_btn.setProperty("secondary", True)
        run_btn.clicked.connect(self._on_run)
        print_btn.clicked.connect(self._on_print)
        self.toolbar_layout.addWidget(run_btn)
        self.toolbar_layout.addWidget(print_btn)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Month (YYYY-MM):", self))
        self._month_input = QLineEdit(date.today().strftime("%Y-%m"), self)
        self._month_input.setFixedWidth(100)
        load_btn = QPushButton("Load Payslips", self)
        load_btn.setProperty("secondary", True)
        load_btn.clicked.connect(self.refresh)
        controls.addWidget(self._month_input)
        controls.addWidget(load_btn)
        controls.addStretch(1)
        self.content_layout.addLayout(controls)

        self._table = DataTable(
            (
                ColumnSpec("employee_code", "Emp Code"),
                ColumnSpec("full_name", "Staff Name"),
                ColumnSpec("department", "Department"),
                ColumnSpec("gross", "Gross", alignment="right"),
                ColumnSpec("deductions", "Deductions + LOP", alignment="right"),
                ColumnSpec("net", "Net Pay", alignment="right"),
            ),
            page_size=50,
            empty_title="No payroll finalized for this month yet",
            parent=self,
        )
        self._table.row_selected.connect(lambda r: setattr(self, "_selected_slip_id", int(r["id"])))
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        month = self._month_input.text().strip()
        slips = self.run_service(self._payroll.list_payslips, self._actor(), month)
        if slips is None:
            return
        self._slips_by_id = {s.id: s for s in slips}
        self._table.set_rows(
            [
                {
                    "id": s.id,
                    "employee_code": s.employee_code,
                    "full_name": s.full_name,
                    "department": s.department,
                    "gross": format_inr(s.gross_paise),
                    "deductions": format_inr(s.fixed_deductions_paise + s.lop_deduction_paise),
                    "net": format_inr(s.net_paise),
                }
                for s in slips
            ]
        )

    def _on_run(self) -> None:
        month = self._month_input.text().strip()
        res = self.run_service(self._payroll.run_month, self._actor(), month=month)
        if res is not None:
            self.message_bar.show_success(
                f"Finalized payroll for {res.month}: {res.staff_count} staff | Net {format_inr(res.total_net_paise)}"
            )
            self.refresh()

    def _on_print(self) -> None:
        if self._selected_slip_id is None or self._selected_slip_id not in self._slips_by_id:
            self.message_bar.show_info("Select a payslip row first.")
            return
        slip = self._slips_by_id[self._selected_slip_id]
        out_path = self.ctx.config.exports_dir / f"payslip_{slip.employee_code}_{slip.month}.pdf"
        user = self._actor()
        build_payslip_pdf(
            out_path,
            school_name=self.ctx.config.school_name,
            payslip=slip,
            generated_by=user.username if user else "",
        )
        self.message_bar.show_success(f"Payslip PDF saved to {out_path}")
