-- 005_exams_grades.sql
-- Exams, per-class subject max/pass marks, and student marks tables.

CREATE TABLE IF NOT EXISTS exams (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    term TEXT NOT NULL DEFAULT 'Term 1',
    start_date TEXT NULL,
    end_date TEXT NULL,
    grading_scheme TEXT NOT NULL DEFAULT 'CBSE_10',
    best_of_n INTEGER NULL,
    is_published INTEGER NOT NULL DEFAULT 0 CHECK (is_published IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (academic_year_id, name)
);

CREATE TABLE IF NOT EXISTS exam_subjects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    class_id INTEGER NOT NULL REFERENCES school_classes(id) ON DELETE CASCADE,
    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    max_theory REAL NOT NULL DEFAULT 80.0,
    max_practical REAL NOT NULL DEFAULT 20.0,
    pass_marks REAL NOT NULL DEFAULT 33.0,
    UNIQUE (exam_id, class_id, subject_id)
);

CREATE TABLE IF NOT EXISTS marks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    theory_marks REAL NOT NULL DEFAULT 0.0,
    practical_marks REAL NOT NULL DEFAULT 0.0,
    is_absent INTEGER NOT NULL DEFAULT 0 CHECK (is_absent IN (0, 1)),
    remarks TEXT NOT NULL DEFAULT '',
    entered_by_user_id INTEGER NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (exam_id, student_id, subject_id)
);

CREATE INDEX IF NOT EXISTS idx_marks_exam_student ON marks(exam_id, student_id);
CREATE INDEX IF NOT EXISTS idx_marks_exam_subject ON marks(exam_id, subject_id);
