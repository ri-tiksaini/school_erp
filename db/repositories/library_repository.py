"""SQLite repository for library_books and library_loans."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso
from models.library import Book, BookLoan


class LibraryRepository:
    def insert_book(
        self,
        conn: sqlite3.Connection,
        *,
        accession_no: str,
        isbn: str,
        title: str,
        author: str,
        category: str,
        total_copies: int,
        daily_fine_paise: int,
    ) -> int:
        now = utc_now_iso()
        cur = conn.execute(
            """
            INSERT INTO library_books (
                accession_no, isbn, title, author, category,
                total_copies, available_copies, daily_fine_paise, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (accession_no, isbn, title, author, category, total_copies, total_copies, daily_fine_paise, now, now),
        )
        return int(cur.lastrowid)

    def get_book(self, conn: sqlite3.Connection, book_id: int) -> Book | None:
        r = conn.execute(
            "SELECT * FROM library_books WHERE id = ? AND deleted_at IS NULL;", (book_id,)
        ).fetchone()
        if r is None:
            return None
        return Book(
            id=int(r["id"]),
            accession_no=str(r["accession_no"]),
            isbn=str(r["isbn"]),
            title=str(r["title"]),
            author=str(r["author"]),
            category=str(r["category"]),
            total_copies=int(r["total_copies"]),
            available_copies=int(r["available_copies"]),
            daily_fine_paise=int(r["daily_fine_paise"]),
        )

    def list_books(self, conn: sqlite3.Connection) -> list[Book]:
        rows = conn.execute(
            "SELECT * FROM library_books WHERE deleted_at IS NULL ORDER BY title ASC;"
        ).fetchall()
        return [
            Book(
                id=int(r["id"]),
                accession_no=str(r["accession_no"]),
                isbn=str(r["isbn"]),
                title=str(r["title"]),
                author=str(r["author"]),
                category=str(r["category"]),
                total_copies=int(r["total_copies"]),
                available_copies=int(r["available_copies"]),
                daily_fine_paise=int(r["daily_fine_paise"]),
            )
            for r in rows
        ]

    def adjust_available(self, conn: sqlite3.Connection, book_id: int, delta: int) -> None:
        conn.execute(
            "UPDATE library_books SET available_copies = available_copies + ?, updated_at = ? WHERE id = ?;",
            (delta, utc_now_iso(), book_id),
        )

    def insert_loan(
        self,
        conn: sqlite3.Connection,
        *,
        book_id: int,
        student_id: int,
        issued_on: str,
        due_on: str,
        issued_by_user_id: int,
    ) -> int:
        now = utc_now_iso()
        cur = conn.execute(
            """
            INSERT INTO library_loans (
                book_id, student_id, issued_on, due_on, status, issued_by_user_id, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, 'ISSUED', ?, ?, ?);
            """,
            (book_id, student_id, issued_on, due_on, issued_by_user_id, now, now),
        )
        return int(cur.lastrowid)

    def get_loan(self, conn: sqlite3.Connection, loan_id: int) -> BookLoan | None:
        r = conn.execute(
            """
            SELECT l.*, b.accession_no, b.title AS book_title, s.full_name AS student_name
            FROM library_loans l
            JOIN library_books b ON b.id = l.book_id
            JOIN students s ON s.id = l.student_id
            WHERE l.id = ?;
            """,
            (loan_id,),
        ).fetchone()
        if r is None:
            return None
        return BookLoan(
            id=int(r["id"]),
            book_id=int(r["book_id"]),
            accession_no=str(r["accession_no"]),
            book_title=str(r["book_title"]),
            student_id=int(r["student_id"]),
            student_name=str(r["student_name"]),
            issued_on=str(r["issued_on"]),
            due_on=str(r["due_on"]),
            returned_on=r["returned_on"],
            fine_paise=int(r["fine_paise"]),
            status=str(r["status"]),
        )

    def mark_returned(
        self, conn: sqlite3.Connection, *, loan_id: int, returned_on: str, fine_paise: int
    ) -> None:
        conn.execute(
            """
            UPDATE library_loans
            SET returned_on = ?, fine_paise = ?, status = 'RETURNED', updated_at = ?
            WHERE id = ?;
            """,
            (returned_on, fine_paise, utc_now_iso(), loan_id),
        )

    def list_loans(self, conn: sqlite3.Connection, *, only_open: bool = False) -> list[BookLoan]:
        where = "WHERE l.status = 'ISSUED'" if only_open else ""
        rows = conn.execute(
            f"""
            SELECT l.*, b.accession_no, b.title AS book_title, s.full_name AS student_name
            FROM library_loans l
            JOIN library_books b ON b.id = l.book_id
            JOIN students s ON s.id = l.student_id
            {where}
            ORDER BY l.id DESC;
            """
        ).fetchall()
        return [
            BookLoan(
                id=int(r["id"]),
                book_id=int(r["book_id"]),
                accession_no=str(r["accession_no"]),
                book_title=str(r["book_title"]),
                student_id=int(r["student_id"]),
                student_name=str(r["student_name"]),
                issued_on=str(r["issued_on"]),
                due_on=str(r["due_on"]),
                returned_on=r["returned_on"],
                fine_paise=int(r["fine_paise"]),
                status=str(r["status"]),
            )
            for r in rows
        ]
    def delete_book(self, conn: sqlite3.Connection, book_id: int) -> bool:
        cur = conn.execute("DELETE FROM library_books WHERE id = ?;", (book_id,))
        return cur.rowcount > 0
