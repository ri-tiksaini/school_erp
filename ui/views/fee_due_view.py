"""Fee defaulters list and daily cashier Day Book closing summary."""

from __future__ import annotations

from datetime import date

from PyQt6.QtWidgets import QInputDialog, QLabel, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm
from services.academic_setup_service import AcademicSetupService
from services.fee_service import FeeService
from services.payment_service import PaymentService
from ui.views.base_view import BaseView
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec
from utils.money import format_inr


class FeeDueView(BaseView):
    """Displays overdue fee defaulters and today's cashier Day Book totals."""

    view_title = "Fee Dues & Day Book"
    breadcrumb = "Finance / Dues & Day Book"
    required_perm = Perm.FEE_VIEW

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._academics = AcademicSetupService(ctx.db_factory, ctx.bus)
        self._fees = FeeService(ctx.db_factory, ctx.bus)
        self._payments = PaymentService(ctx.db_factory, ctx.bus)

        rev_btn = QPushButton("Reverse / Cancel Receipt", self)
        rev_btn.setProperty("danger", True)
        rev_btn.clicked.connect(self._on_cancel_receipt)
        self.toolbar_layout.addWidget(rev_btn)
        refresh_btn = QPushButton("Refresh", self)
        refresh_btn.setProperty("secondary", True)
        refresh_btn.clicked.connect(self.refresh)
        self.toolbar_layout.addWidget(refresh_btn)

        self._daybook_label = QLabel("", self)
        self._daybook_label.setStyleSheet("font-weight: 600;")
        self.content_layout.addWidget(self._daybook_label)

        self._table = DataTable(
            (
                ColumnSpec("admission_no", "Admission No"),
                ColumnSpec("full_name", "Student Name"),
                ColumnSpec("section_label", "Section"),
                ColumnSpec("due", "Overdue Balance", alignment="right"),
            ),
            page_size=50,
            empty_title="No overdue fee defaulters",
            parent=self,
        )
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        today = date.today().isoformat()
        daybook = self.run_service(self._payments.day_book, self._actor(), target_date=today)
        if daybook is not None:
            modes = ", ".join(f"{m}: {format_inr(v)}" for m, v in sorted(daybook.by_mode_paise.items()))
            self._daybook_label.setText(
                f"Today's Day Book ({today}): Net {format_inr(daybook.total_net_paise)} "
                f"({daybook.receipt_count} vouchers) {f'[{modes}]' if modes else ''}"
            )

        ay = self._academics.get_current_year()
        if ay is None:
            self._table.set_rows([])
            return
        defaulters = self.run_service(
            self._fees.defaulters_report, self._actor(), academic_year_id=ay.id, as_of_date=today
        )
        if defaulters is None:
            return
        self._table.set_rows(
            [
                {
                    "admission_no": d.admission_no,
                    "full_name": d.full_name,
                    "section_label": d.section_label,
                    "due": format_inr(d.due_paise),
                }
                for d in defaulters
            ]
        )

    def _on_cancel_receipt(self) -> None:
        receipt_no, ok = QInputDialog.getText(self, "Reverse Receipt", "Enter Receipt Number to reverse (e.g. RCPT-2026-27-00001):")
        if not ok or not receipt_no.strip():
            return
        reason, ok2 = QInputDialog.getText(self, "Reversal Reason", "Mandatory audit reason (min 5 chars):")
        if not ok2 or not reason.strip():
            return
        rev = self.run_service(
            self._payments.cancel_receipt,
            self._actor(),
            receipt_no=receipt_no.strip(),
            reason=reason.strip(),
        )
        if rev is not None:
            self.message_bar.show_success(f"Receipt reversed via linked entry {rev.receipt_no}.")
            self.refresh()
