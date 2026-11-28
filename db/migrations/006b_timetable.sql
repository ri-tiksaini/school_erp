-- 006b_timetable.sql
-- Weekly timetable slots with hard section/teacher/room uniqueness and daily substitutions.

CREATE TABLE IF NOT EXISTS timetable_slots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id) ON DELETE CASCADE,
    section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
    day_of_week INTEGER NOT NULL CHECK (day_of_week BETWEEN 1 AND 6),
    period_no INTEGER NOT NULL CHECK (period_no BETWEEN 1 AND 12),
    subject_id INTEGER NOT NULL REFERENCES subjects(id),
    teacher_user_id INTEGER NOT NULL REFERENCES users(id),
    room_no TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (academic_year_id, section_id, day_of_week, period_no),
    UNIQUE (academic_year_id, teacher_user_id, day_of_week, period_no)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_timetable_room_slot
    ON timetable_slots(academic_year_id, room_no, day_of_week, period_no)
    WHERE room_no != '';

CREATE TABLE IF NOT EXISTS timetable_substitutions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slot_id INTEGER NOT NULL REFERENCES timetable_slots(id) ON DELETE CASCADE,
    sub_date TEXT NOT NULL,
    substitute_teacher_user_id INTEGER NOT NULL REFERENCES users(id),
    reason TEXT NOT NULL DEFAULT '',
    created_by_user_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    UNIQUE (slot_id, sub_date)
);

CREATE INDEX IF NOT EXISTS idx_timetable_subs_date
    ON timetable_substitutions(sub_date);
