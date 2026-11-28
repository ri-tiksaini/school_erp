-- 010b_promotion_alumni.sql
-- Promotion batch audit trail supporting single-transaction execution and 24-hour rollback.

CREATE TABLE IF NOT EXISTS promotion_batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    from_year_id INTEGER NOT NULL REFERENCES academic_years(id),
    to_year_id INTEGER NOT NULL REFERENCES academic_years(id),
    promoted_count INTEGER NOT NULL DEFAULT 0,
    graduated_count INTEGER NOT NULL DEFAULT 0,
    held_back_count INTEGER NOT NULL DEFAULT 0,
    carry_forward_total_paise INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'EXECUTED' CHECK (status IN ('EXECUTED', 'ROLLED_BACK')),
    executed_by_user_id INTEGER NOT NULL REFERENCES users(id),
    executed_at TEXT NOT NULL,
    rolled_back_at TEXT NULL
);

CREATE TABLE IF NOT EXISTS promotion_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL REFERENCES promotion_batches(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students(id),
    old_enrollment_id INTEGER NOT NULL REFERENCES enrollments(id),
    new_enrollment_id INTEGER NULL REFERENCES enrollments(id),
    carry_forward_ledger_id INTEGER NULL REFERENCES student_fee_ledgers(id),
    action TEXT NOT NULL CHECK (action IN ('PROMOTED', 'HELD_BACK', 'GRADUATED')),
    carry_forward_paise INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_promotion_items_batch ON promotion_items(batch_id);
