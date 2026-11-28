"""Library catalog and book loan dataclasses."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Book:
    id: int
    accession_no: str
    isbn: str
    title: str
    author: str
    category: str
    total_copies: int
    available_copies: int
    daily_fine_paise: int


@dataclass(frozen=True, slots=True)
class BookLoan:
    id: int
    book_id: int
    accession_no: str
    book_title: str
    student_id: int
    student_name: str
    issued_on: str
    due_on: str
    returned_on: str | None
    fine_paise: int
    status: str
