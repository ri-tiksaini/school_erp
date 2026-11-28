-- 003_academics.sql
-- Academic years, classes, sections, subjects, teacher allocations, and student enrollments.

CREATE TABLE IF NOT EXISTS academic_years (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    is_current INTEGER NOT NULL DEFAULT 0 CHECK (is_current IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS school_classes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    grade_order INTEGER NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    class_id INTEGER NOT NULL REFERENCES school_classes(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    capacity INTEGER NOT NULL DEFAULT 60,
    class_teacher_user_id INTEGER NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    UNIQUE (class_id, name)
);

CREATE INDEX IF NOT EXISTS idx_sections_class_id ON sections(class_id);

CREATE TABLE IF NOT EXISTS subjects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    is_elective INTEGER NOT NULL DEFAULT 0 CHECK (is_elective IN (0, 1)),
    max_marks INTEGER NOT NULL DEFAULT 100,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS class_subjects (
    class_id INTEGER NOT NULL REFERENCES school_classes(id) ON DELETE CASCADE,
    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    PRIMARY KEY (class_id, subject_id)
);

CREATE TABLE IF NOT EXISTS teacher_allocations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id) ON DELETE CASCADE,
    section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    teacher_user_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    UNIQUE (academic_year_id, section_id, subject_id)
);

CREATE INDEX IF NOT EXISTS idx_teacher_alloc_teacher
    ON teacher_allocations(teacher_user_id, academic_year_id);

CREATE TABLE IF NOT EXISTS enrollments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id) ON DELETE CASCADE,
    section_id INTEGER NOT NULL REFERENCES sections(id),
    roll_no INTEGER NULL,
    status TEXT NOT NULL DEFAULT 'ACTIVE'
        CHECK (status IN ('ACTIVE', 'TRANSFERRED', 'COMPLETED', 'WITHDRAWN')),
    enrolled_on TEXT NOT NULL,
    ended_on TEXT NULL,
    transfer_reason TEXT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_enrollments_section
    ON enrollments(academic_year_id, section_id, status);
CREATE INDEX IF NOT EXISTS idx_enrollments_student
    ON enrollments(student_id, academic_year_id, status);
