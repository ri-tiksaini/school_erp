-- 012_audit_settings.sql
-- Application key-value settings and encrypted backup history log.

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_by_user_id INTEGER NULL REFERENCES users(id),
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS backup_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    label TEXT NOT NULL DEFAULT 'manual',
    created_by_user_id INTEGER NULL REFERENCES users(id),
    created_at TEXT NOT NULL
);
