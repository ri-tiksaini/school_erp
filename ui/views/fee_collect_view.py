"""Fee collection screen following Part 4 UI wiring: SearchBar -> Ledger -> MoneyField -> Receipt PDF."""

from __future__ import annotations

from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm
from models.search import SearchHit
from printing.builders.receipt_pdf import build_receipt_pdf
from services.academic_setup_service import AcademicSetupService
from services.fee_service import FeeService
from services.payment_service import PaymentService
from services.search_service import SearchService
from ui.views.base_view import BaseView
from ui.widgets.data_table import DataTable
from ui.widgets.money_field import MoneyField
from ui.widgets.search_bar import SearchBar
from ui.widgets.table_model import ColumnSpec
from utils.money import format_inr


class FeeCollectView(BaseView):
    """Collects student fees in exact integer paise and prints ReportLab receipts."""

    view_title = "Collect Fees"
    breadcrumb = "Finance / Collect Fees"
    required_perm = Perm.FEE_COLLECT

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._academics = AcademicSetupService(ctx.db_factory, ctx.bus)
        self._search = SearchService(ctx.db_factory, ctx.bus)
        self._fees = FeeService(ctx.db_factory, ctx.bus)
        self._payments = PaymentService(ctx.db_factory, ctx.bus)
        self._current_hit: SearchHit | None = None

        search_row = QHBoxLayout()
        self._search_bar = SearchBar(
            placeholder="Enter admission number or name and press Enter...", parent=self
        )
        self._search_bar.scan_submitted.connect(self._on_find_student)
        find_btn = QPushButton("Load Ledger", self)
        find_btn.setProperty("secondary", True)
        find_btn.clicked.connect(lambda: self._on_find_student(self._search_bar.text().strip()))
        search_row.addWidget(self._search_bar, stretch=1)
        search_row.addWidget(find_btn)
        self.content_layout.addLayout(search_row)

        self._student_banner = QLabel("No student selected.", self)
        self._student_banner.setStyleSheet("font-weight: 600;")
        self.content_layout.addWidget(self._student_banner)

        self._table = DataTable(
            (
                ColumnSpec("head_name", "Fee Head"),
                ColumnSpec("due_date", "Due Date", alignment="center"),
                ColumnSpec("billed", "Billed", alignment="right"),
                ColumnSpec("concession", "Concession", alignment="right"),
                ColumnSpec("paid", "Paid", alignment="right"),
                ColumnSpec("balance", "Balance", alignment="right"),
            ),
            page_size=25,
            empty_title="Search for a student to view their fee ledger",
            parent=self,
        )
        self.content_layout.addWidget(self._table, stretch=1)

        pay_row = QHBoxLayout()
        pay_row.addWidget(QLabel("Amount:", self))
        self._amount_field = MoneyField(parent=self)
        self._amount_field.setFixedWidth(140)
        pay_row.addWidget(self._amount_field)

        pay_row.addWidget(QLabel("Mode:", self))
        self._mode_combo = QComboBox(self)
        self._mode_combo.addItems(["CASH", "UPI", "BANK_TRANSFER", "CHEQUE", "CARD"])
        pay_row.addWidget(self._mode_combo)

        pay_row.addWidget(QLabel("Ref:", self))
        self._ref_input = QLineEdit(self)
        self._ref_input.setPlaceholderText("UPI/Cheque ref (optional)")
        pay_row.addWidget(self._ref_input, stretch=1)

        collect_btn = QPushButton("Collect & Print Receipt", self)
        collect_btn.clicked.connect(self._on_collect)
        pay_row.addWidget(collect_btn)
        self.content_layout.addLayout(pay_row)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def _on_find_student(self, query: str) -> None:
        if not query:
            return
        hit = self.run_service(self._search.exact, self._actor(), query)
        if hit is None:
            hits = self.run_service(self._search.quick, self._actor(), query, limit=5) or []
            student_hits = [h for h in hits if h.entity_type == "student"]
            hit = student_hits[0] if student_hits else None
        if hit is None or hit.entity_type != "student":
            self.message_bar.show_info(f"No student found matching '{query}'.")
            return
        self._current_hit = hit
        self._load_ledger()

    def _load_ledger(self) -> None:
        ay = self._academics.get_current_year()
        if ay is None or self._current_hit is None:
            return
        ledger = self.run_service(
            self._fees.ledger,
            self._actor(),
            student_id=self._current_hit.entity_id,
            academic_year_id=ay.id,
        )
        if ledger is None:
            return
        self._student_banner.setText(
            f"{self._current_hit.title} ({self._current_hit.identifier}) | "
            f"Total Due: {format_inr(ledger.total_balance_paise)} | "
            f"Credit: {format_inr(ledger.credit_balance_paise)}"
        )
        self._amount_field.set_paise(ledger.total_balance_paise)
        self._table.set_rows(
            [
                {
                    "head_name": r.head_name,
                    "due_date": r.due_date,
                    "billed": format_inr(r.billed_paise),
                    "concession": format_inr(r.concession_paise),
                    "paid": format_inr(r.paid_paise),
                    "balance": format_inr(r.balance_paise),
                }
                for r in ledger.rows
            ]
        )

    def _on_collect(self) -> None:
        ay = self._academics.get_current_year()
        if ay is None or self._current_hit is None:
            self.message_bar.show_info("Select a student first.")
            return
        amt = self.run_service(self._amount_field.paise)
        if amt is None:
            return
        receipt = self.run_service(
            self._payments.collect,
            self._actor(),
            student_id=self._current_hit.entity_id,
            academic_year_id=ay.id,
            amount_paise=amt,
            mode=self._mode_combo.currentText(),
            reference_no=self._ref_input.text().strip(),
            fiscal_year=ay.name,
        )
        if receipt is None:
            return

        pdf_path = self.ctx.config.exports_dir / f"{receipt.receipt_no.replace('/', '_')}.pdf"
        user = self._actor()
        build_receipt_pdf(
            pdf_path,
            school_name=self.ctx.config.school_name,
            receipt=receipt,
            student_name=self._current_hit.title,
            admission_no=self._current_hit.identifier,
            generated_by=user.username if user else "",
        )
        self.message_bar.show_success(
            f"Collected {format_inr(receipt.amount_paise)} | Receipt {receipt.receipt_no} saved to {pdf_path}"
        )
        self._load_ledger()
