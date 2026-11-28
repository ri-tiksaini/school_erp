-- 004_attendance.sql
-- Daily & period-wise attendance records, day locks, and holiday calendar.

CREATE TABLE IF NOT EXISTS attendance_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id) ON DELETE CASCADE,
    section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    att_date TEXT NOT NULL,
    period_no INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK (status IN ('P', 'A', 'L', 'E')),
    remarks TEXT NOT NULL DEFAULT '',
    marked_by_user_id INTEGER NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (student_id, att_date, period_no)
);

CREATE INDEX IF NOT EXISTS idx_attendance_section_date
    ON attendance_records(section_id, att_date, period_no);
CREATE INDEX IF NOT EXISTS idx_attendance_student_date
    ON attendance_records(student_id, att_date);

CREATE TABLE IF NOT EXISTS attendance_day_locks (
    att_date TEXT PRIMARY KEY,
    locked_by_user_id INTEGER NOT NULL REFERENCES users(id),
    locked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS school_holidays (
    holiday_date TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created_at TEXT NOT NULL
);
