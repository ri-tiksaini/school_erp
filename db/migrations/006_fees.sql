-- 006_fees.sql
-- Immutable integer-paise fee structures, head-wise ledgers, credit balances, and reversal-only payments.

CREATE TABLE IF NOT EXISTS fee_structures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id) ON DELETE CASCADE,
    class_id INTEGER NOT NULL REFERENCES school_classes(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (academic_year_id, class_id, name)
);

CREATE TABLE IF NOT EXISTS fee_heads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    structure_id INTEGER NOT NULL REFERENCES fee_structures(id) ON DELETE CASCADE,
    head_name TEXT NOT NULL,
    amount_paise INTEGER NOT NULL CHECK (amount_paise >= 0),
    due_date TEXT NOT NULL,
    late_fee_per_day_paise INTEGER NOT NULL DEFAULT 0 CHECK (late_fee_per_day_paise >= 0),
    is_proratable INTEGER NOT NULL DEFAULT 1 CHECK (is_proratable IN (0, 1))
);

CREATE TABLE IF NOT EXISTS student_fee_ledgers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id) ON DELETE CASCADE,
    head_id INTEGER NULL REFERENCES fee_heads(id),
    head_name TEXT NOT NULL,
    due_date TEXT NOT NULL,
    billed_paise INTEGER NOT NULL DEFAULT 0 CHECK (billed_paise >= 0),
    concession_paise INTEGER NOT NULL DEFAULT 0 CHECK (concession_paise >= 0),
    paid_paise INTEGER NOT NULL DEFAULT 0 CHECK (paid_paise >= 0),
    late_fee_per_day_paise INTEGER NOT NULL DEFAULT 0 CHECK (late_fee_per_day_paise >= 0),
    is_proratable INTEGER NOT NULL DEFAULT 1 CHECK (is_proratable IN (0, 1)),
    late_fee_applied_date TEXT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_fee_ledgers_student_year
    ON student_fee_ledgers(student_id, academic_year_id);

CREATE TABLE IF NOT EXISTS student_credit_balances (
    student_id INTEGER PRIMARY KEY REFERENCES students(id) ON DELETE CASCADE,
    credit_paise INTEGER NOT NULL DEFAULT 0 CHECK (credit_paise >= 0),
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_no TEXT NOT NULL UNIQUE,
    student_id INTEGER NOT NULL REFERENCES students(id),
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id),
    amount_paise INTEGER NOT NULL,
    credit_delta_paise INTEGER NOT NULL DEFAULT 0,
    mode TEXT NOT NULL CHECK (mode IN ('CASH', 'UPI', 'BANK_TRANSFER', 'CHEQUE', 'CARD', 'CREDIT_APPLIED')),
    reference_no TEXT NOT NULL DEFAULT '',
    entry_type TEXT NOT NULL CHECK (entry_type IN ('PAYMENT', 'REVERSAL', 'REFUND', 'CREDIT_APPLY')),
    reversed_payment_id INTEGER NULL REFERENCES payments(id),
    reason TEXT NULL,
    collected_by_user_id INTEGER NOT NULL REFERENCES users(id),
    collected_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_payments_student ON payments(student_id, collected_at);
CREATE INDEX IF NOT EXISTS idx_payments_date ON payments(collected_at);

CREATE TABLE IF NOT EXISTS payment_allocations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payment_id INTEGER NOT NULL REFERENCES payments(id),
    ledger_id INTEGER NOT NULL REFERENCES student_fee_ledgers(id),
    amount_paise INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_payment_allocations_payment ON payment_allocations(payment_id);

-- Financial integrity: payments and allocations can NEVER be deleted, only reversed.
CREATE TRIGGER IF NOT EXISTS trg_payments_no_delete
BEFORE DELETE ON payments
BEGIN
    SELECT RAISE(ABORT, 'Financial payments cannot be deleted; create a reversal entry instead');
END;

CREATE TRIGGER IF NOT EXISTS trg_payment_allocations_no_delete
BEFORE DELETE ON payment_allocations
BEGIN
    SELECT RAISE(ABORT, 'Financial payment_allocations cannot be deleted');
END;
