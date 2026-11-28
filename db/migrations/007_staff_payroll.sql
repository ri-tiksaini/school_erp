-- 007_staff_payroll.sql
-- Staff attendance, leave requests, salary structures, payroll runs, and immutable payslip snapshots.

CREATE TABLE IF NOT EXISTS staff_attendance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    staff_id INTEGER NOT NULL REFERENCES staff(id) ON DELETE CASCADE,
    att_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('P', 'A', 'L', 'LEAVE')),
    marked_by_user_id INTEGER NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    UNIQUE (staff_id, att_date)
);

CREATE TABLE IF NOT EXISTS leave_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    staff_id INTEGER NOT NULL REFERENCES staff(id) ON DELETE CASCADE,
    leave_type TEXT NOT NULL CHECK (leave_type IN ('CL', 'SL', 'EL', 'LWP')),
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    days_count INTEGER NOT NULL CHECK (days_count > 0),
    is_paid INTEGER NOT NULL DEFAULT 1 CHECK (is_paid IN (0, 1)),
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED')),
    reason TEXT NOT NULL DEFAULT '',
    reviewed_by_user_id INTEGER NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_leave_requests_staff ON leave_requests(staff_id, status);

CREATE TABLE IF NOT EXISTS salary_structures (
    staff_id INTEGER PRIMARY KEY REFERENCES staff(id) ON DELETE CASCADE,
    basic_paise INTEGER NOT NULL CHECK (basic_paise >= 0),
    allowances_paise INTEGER NOT NULL DEFAULT 0 CHECK (allowances_paise >= 0),
    deductions_paise INTEGER NOT NULL DEFAULT 0 CHECK (deductions_paise >= 0),
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payroll_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT NOT NULL UNIQUE,
    staff_count INTEGER NOT NULL,
    total_gross_paise INTEGER NOT NULL,
    total_deductions_paise INTEGER NOT NULL,
    total_net_paise INTEGER NOT NULL,
    run_by_user_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payslips (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payroll_run_id INTEGER NOT NULL REFERENCES payroll_runs(id),
    month TEXT NOT NULL,
    staff_id INTEGER NOT NULL REFERENCES staff(id),
    employee_code_snap TEXT NOT NULL,
    full_name_snap TEXT NOT NULL,
    department_snap TEXT NOT NULL,
    designation_snap TEXT NOT NULL,
    basic_paise INTEGER NOT NULL,
    allowances_paise INTEGER NOT NULL,
    gross_paise INTEGER NOT NULL,
    fixed_deductions_paise INTEGER NOT NULL,
    unpaid_leave_days INTEGER NOT NULL DEFAULT 0,
    lop_deduction_paise INTEGER NOT NULL DEFAULT 0,
    net_paise INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (month, staff_id)
);

CREATE INDEX IF NOT EXISTS idx_payslips_month ON payslips(month);

-- Historical payslips are immutable snapshots so reprints are always identical.
CREATE TRIGGER IF NOT EXISTS trg_payslips_no_update
BEFORE UPDATE ON payslips
BEGIN
    SELECT RAISE(ABORT, 'Finalized payslips are immutable snapshots and cannot be updated');
END;

CREATE TRIGGER IF NOT EXISTS trg_payslips_no_delete
BEFORE DELETE ON payslips
BEGIN
    SELECT RAISE(ABORT, 'Finalized payslips cannot be deleted');
END;
