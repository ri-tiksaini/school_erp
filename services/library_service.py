"""Library catalog, book issue/return circulation, and integer-paise overdue fine service."""

from __future__ import annotations

from datetime import date, timedelta
import sqlite3

from core.events import EventBus
from core.exceptions import ConflictError, NotFoundError, PermissionDenied, ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.library_repository import LibraryRepository
from db.repositories.sequence_repository import SequenceRepository
from db.transaction import transaction
from models.library import Book, BookLoan
from models.user import User
from security.input_sanitizer import sanitize_text
from services.audit_service import AuditService
from utils.validators import validate_iso_date


class LibraryService:
    """Manages book inventory, atomic circulation, and exact overdue fine calculation."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._lib = LibraryRepository()
        self._seq = SequenceRepository()
        self._audit = AuditService(db_factory, bus)

    def _guard(self, actor: User | None) -> User:
        try:
            require(actor, Perm.LIBRARY_MANAGE)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor, permission=Perm.LIBRARY_MANAGE, entity_type="library"
            )
            raise
        assert actor is not None
        return actor

    def add_book(
        self,
        actor: User | None,
        *,
        title: str,
        author: str = "",
        isbn: str = "",
        category: str = "General",
        total_copies: int = 1,
        daily_fine_paise: int = 500,
    ) -> Book:
        authed = self._guard(actor)
        clean_title = sanitize_text(title, max_length=200)
        if not clean_title or total_copies < 1:
            raise ValidationError("Book title and at least 1 copy are required.")
        with transaction(self._db_factory, self._bus) as tx:
            seq, _ = self._seq.next_block(tx.conn, seq_key="book_accession", fiscal_year="ALL", count=1)
            acc_no = f"BK-{seq:06d}"
            book_id = self._lib.insert_book(
                tx.conn,
                accession_no=acc_no,
                isbn=sanitize_text(isbn, max_length=32),
                title=clean_title,
                author=sanitize_text(author, max_length=120),
                category=sanitize_text(category, max_length=60) or "General",
                total_copies=int(total_copies),
                daily_fine_paise=int(daily_fine_paise),
            )
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="BOOK_ADDED",
                entity_type="library_book",
                entity_id=str(book_id),
                after={"accession_no": acc_no, "title": clean_title, "copies": total_copies},
            )
            book = self._lib.get_book(tx.conn, book_id)
        assert book is not None
        return book

    def list_books(self, actor: User | None) -> list[Book]:
        self._guard(actor)
        conn = self._db_factory.open()
        try:
            return self._lib.list_books(conn)
        finally:
            conn.close()

    def issue_book(
        self,
        actor: User | None,
        *,
        book_id: int,
        student_id: int,
        issued_on: str | None = None,
        loan_days: int = 14,
    ) -> BookLoan:
        authed = self._guard(actor)
        issue_date = (
            validate_iso_date(issued_on, field="issued_on", required=True)
            if issued_on
            else date.today().isoformat()
        )
        assert issue_date is not None
        due_date = (date.fromisoformat(issue_date) + timedelta(days=max(1, loan_days))).isoformat()

        with transaction(self._db_factory, self._bus) as tx:
            book = self._lib.get_book(tx.conn, book_id)
            if book is None:
                raise NotFoundError(f"Book {book_id} not found.")
            if book.available_copies <= 0:
                raise ConflictError(f"No available copies of '{book.title}'.")
            self._lib.adjust_available(tx.conn, book_id, -1)
            loan_id = self._lib.insert_loan(
                tx.conn,
                book_id=book_id,
                student_id=student_id,
                issued_on=issue_date,
                due_on=due_date,
                issued_by_user_id=authed.id,
            )
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="BOOK_ISSUED",
                entity_type="library_loan",
                entity_id=str(loan_id),
                after={"book_id": book_id, "student_id": student_id, "due_on": due_date},
            )
            loan = self._lib.get_loan(tx.conn, loan_id)
        assert loan is not None
        return loan

    def return_book(
        self, actor: User | None, *, loan_id: int, returned_on: str | None = None
    ) -> BookLoan:
        authed = self._guard(actor)
        ret_date = (
            validate_iso_date(returned_on, field="returned_on", required=True)
            if returned_on
            else date.today().isoformat()
        )
        assert ret_date is not None

        with transaction(self._db_factory, self._bus) as tx:
            loan = self._lib.get_loan(tx.conn, loan_id)
            if loan is None:
                raise NotFoundError(f"Loan {loan_id} not found.")
            if loan.status == "RETURNED":
                raise ConflictError("This loan has already been returned.")
            book = self._lib.get_book(tx.conn, loan.book_id)
            assert book is not None
            overdue_days = max(0, (date.fromisoformat(ret_date) - date.fromisoformat(loan.due_on)).days)
            fine_paise = overdue_days * book.daily_fine_paise

            self._lib.mark_returned(
                tx.conn, loan_id=loan_id, returned_on=ret_date, fine_paise=fine_paise
            )
            self._lib.adjust_available(tx.conn, loan.book_id, 1)
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="BOOK_RETURNED",
                entity_type="library_loan",
                entity_id=str(loan_id),
                after={"returned_on": ret_date, "overdue_days": overdue_days, "fine_paise": fine_paise},
            )
            updated = self._lib.get_loan(tx.conn, loan_id)
        assert updated is not None
        return updated

    def list_loans(self, actor: User | None, *, only_open: bool = False) -> list[BookLoan]:
        self._guard(actor)
        conn = self._db_factory.open()
        try:
            return self._lib.list_loans(conn, only_open=only_open)
        finally:
            conn.close()
    def delete_book(self, actor: User | None, book_id: int) -> None:
        require(actor, Perm.LIBRARY_MANAGE)
        try:
            with transaction(self._db_factory, self._bus) as tx:
                if not self._lib.delete_book(tx.conn, book_id):
                    raise NotFoundError(f"Book {book_id} not found.")
                self._audit.record_in_tx(
                    tx,
                    user_id=actor.id if actor else None,
                    action="LIBRARY_BOOK_DELETED",
                    entity_type="library_book",
                    entity_id=str(book_id),
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError("Cannot delete book while loan records reference it.") from exc
