"""Library book catalog with Add, Issue Book, and Delete Book."""

from __future__ import annotations

from PyQt6.QtWidgets import QInputDialog, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm
from services.library_service import LibraryService
from services.student_service import StudentService
from ui.views.base_view import BaseView
from ui.widgets.confirm_dialog import confirm_action
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec


class LibraryCatalogView(BaseView):
    view_title = "Library Catalog"
    breadcrumb = "Operations / Library"
    required_perm = Perm.LIBRARY_MANAGE

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._lib = LibraryService(ctx.db_factory, ctx.bus)
        self._students = StudentService(ctx.db_factory, files_dir=ctx.config.files_dir, bus=ctx.bus)

        add_btn = QPushButton("+ Add Book", self)
        add_btn.clicked.connect(self._on_add)
        issue_btn = QPushButton("Issue Selected Book", self)
        issue_btn.setProperty("secondary", True)
        issue_btn.clicked.connect(self._on_issue)
        del_btn = QPushButton("Delete Selected", self)
        del_btn.setProperty("danger", True)
        del_btn.clicked.connect(self._on_delete)
        self.toolbar_layout.addWidget(add_btn)
        self.toolbar_layout.addWidget(issue_btn)
        self.toolbar_layout.addWidget(del_btn)

        self._table = DataTable(
            (
                ColumnSpec("isbn", "ISBN"),
                ColumnSpec("title", "Title"),
                ColumnSpec("author", "Author"),
                ColumnSpec("total_copies", "Total", alignment="right"),
                ColumnSpec("available_copies", "Available", alignment="right"),
            ),
            page_size=50,
            empty_title="No books in library catalog",
            parent=self,
        )
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        books = self.run_service(self._lib.list_books, self._actor())
        if books is None:
            return
        self._table.set_rows(
            [
                {
                    "id": b.id,
                    "isbn": b.isbn,
                    "title": b.title,
                    "author": b.author,
                    "total_copies": b.total_copies,
                    "available_copies": b.available_copies,
                }
                for b in books
            ]
        )

    def _on_add(self) -> None:
        isbn, ok = QInputDialog.getText(self, "Add Book", "ISBN:")
        if not ok or not isbn.strip():
            return
        title, ok2 = QInputDialog.getText(self, "Add Book", "Book title:")
        if not ok2 or not title.strip():
            return
        author, ok3 = QInputDialog.getText(self, "Add Book", "Author:")
        if not ok3:
            return
        copies, ok4 = QInputDialog.getInt(self, "Copies", "Total copies:", 1, 1, 500)
        if not ok4:
            return
        created = self.run_service(
            self._lib.add_book, self._actor(), isbn=isbn, title=title, author=author, total_copies=copies
        )
        if created is not None:
            self.message_bar.show_success(f"Added '{created.title}' to catalog.")
            self.refresh()

    def _on_issue(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select a book to issue.")
            return
        students = self.run_service(self._students.list_students, self._actor())
        if not students:
            self.message_bar.show_info("Admit a student first to issue a book.")
            return
        choices = [f"{s.admission_no} — {s.full_name}" for s in students]
        chosen, ok = QInputDialog.getItem(self, "Issue Book", f"Issue '{row['title']}' to:", choices, 0, False)
        if not ok:
            return
        student = students[choices.index(chosen)]
        loan = self.run_service(
            self._lib.issue_book, self._actor(), book_id=int(row["id"]), student_id=student.id
        )
        if loan is not None:
            self.message_bar.show_success(f"Issued '{row['title']}' to {student.full_name} (due {loan.due_date}).")
            self.refresh()

    def _on_delete(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select a book to delete.")
            return
        if not confirm_action(
            self,
            title="Delete Book",
            message=f"Delete '{row['title']}' (ISBN: {row['isbn']}) from the catalog?",
            confirm_label="Delete",
        ):
            return
        self.run_service(self._lib.delete_book, self._actor(), int(row["id"]))
        if not self.message_bar.isVisible():
            self.message_bar.show_success("Book deleted from catalog.")
            self.refresh()
