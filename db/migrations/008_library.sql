-- 008_library.sql
-- Library catalog and book circulation with integer-paise overdue fines.

CREATE TABLE IF NOT EXISTS library_books (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    accession_no TEXT NOT NULL UNIQUE,
    isbn TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'General',
    total_copies INTEGER NOT NULL DEFAULT 1 CHECK (total_copies >= 0),
    available_copies INTEGER NOT NULL DEFAULT 1 CHECK (available_copies >= 0),
    daily_fine_paise INTEGER NOT NULL DEFAULT 500 CHECK (daily_fine_paise >= 0),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT NULL
);

CREATE TABLE IF NOT EXISTS library_loans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id INTEGER NOT NULL REFERENCES library_books(id),
    student_id INTEGER NOT NULL REFERENCES students(id),
    issued_on TEXT NOT NULL,
    due_on TEXT NOT NULL,
    returned_on TEXT NULL,
    fine_paise INTEGER NOT NULL DEFAULT 0 CHECK (fine_paise >= 0),
    status TEXT NOT NULL DEFAULT 'ISSUED' CHECK (status IN ('ISSUED', 'RETURNED')),
    issued_by_user_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_library_loans_status ON library_loans(status, due_on);
CREATE INDEX IF NOT EXISTS idx_library_loans_student ON library_loans(student_id, status);
