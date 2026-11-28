"""Library active loans and return/fine processing screen."""

from __future__ import annotations

from PyQt6.QtWidgets import QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm
from services.library_service import LibraryService
from ui.views.base_view import BaseView
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec
from utils.money import format_inr


class LibraryCirculationView(BaseView):
    view_title = "Library Circulation"
    breadcrumb = "Operations / Circulation"
    required_perm = Perm.LIBRARY_MANAGE

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._lib = LibraryService(ctx.db_factory, ctx.bus)
        self._selected_loan_id: int | None = None

        ret_btn = QPushButton("Mark Returned", self)
        ret_btn.clicked.connect(self._on_return)
        self.toolbar_layout.addWidget(ret_btn)

        self._table = DataTable(
            (
                ColumnSpec("accession_no", "Accession No"),
                ColumnSpec("book_title", "Book"),
                ColumnSpec("student_name", "Student"),
                ColumnSpec("issued_on", "Issued"),
                ColumnSpec("due_on", "Due"),
                ColumnSpec("status", "Status", alignment="center"),
                ColumnSpec("fine", "Fine", alignment="right"),
            ),
            page_size=50,
            empty_title="No library loans recorded",
            parent=self,
        )
        self._table.row_selected.connect(lambda r: setattr(self, "_selected_loan_id", int(r["id"])))
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        loans = self.run_service(self._lib.list_loans, self._actor())
        if loans is None:
            return
        self._table.set_rows(
            [
                {
                    "id": l.id,
                    "accession_no": l.accession_no,
                    "book_title": l.book_title,
                    "student_name": l.student_name,
                    "issued_on": l.issued_on,
                    "due_on": l.due_on,
                    "status": l.status,
                    "fine": format_inr(l.fine_paise),
                }
                for l in loans
            ]
        )

    def _on_return(self) -> None:
        if self._selected_loan_id is None:
            self.message_bar.show_info("Select an issued loan row first.")
            return
        returned = self.run_service(self._lib.return_book, self._actor(), loan_id=self._selected_loan_id)
        if returned is not None:
            self.message_bar.show_success(
                f"Returned '{returned.book_title}' | Fine: {format_inr(returned.fine_paise)}"
            )
            self.refresh()
