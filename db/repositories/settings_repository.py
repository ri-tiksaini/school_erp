"""SQLite repository for app_settings and backup_history."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from db.repositories.base_repository import utc_now_iso


class SettingsRepository:
    def get(self, conn: sqlite3.Connection, key: str) -> Any | None:
        row = conn.execute("SELECT value_json FROM app_settings WHERE key = ?;", (key,)).fetchone()
        if row is None:
            return None
        return json.loads(str(row["value_json"]))

    def set(self, conn: sqlite3.Connection, *, key: str, value: Any, user_id: int | None) -> None:
        conn.execute(
            """
            INSERT INTO app_settings (key, value_json, updated_by_user_id, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(key)
            DO UPDATE SET
                value_json = excluded.value_json,
                updated_by_user_id = excluded.updated_by_user_id,
                updated_at = excluded.updated_at;
            """,
            (key, json.dumps(value), user_id, utc_now_iso()),
        )

    def list_all(self, conn: sqlite3.Connection) -> dict[str, Any]:
        rows = conn.execute("SELECT key, value_json FROM app_settings ORDER BY key ASC;").fetchall()
        return {str(r["key"]): json.loads(str(r["value_json"])) for r in rows}

    def record_backup(
        self,
        conn: sqlite3.Connection,
        *,
        filename: str,
        sha256: str,
        size_bytes: int,
        label: str,
        user_id: int | None,
    ) -> int:
        cur = conn.execute(
            """
            INSERT INTO backup_history (filename, sha256, size_bytes, label, created_by_user_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (filename, sha256, size_bytes, label, user_id, utc_now_iso()),
        )
        return int(cur.lastrowid)

    def vacuum_into(self, conn: sqlite3.Connection, target_path: str) -> None:
        """Create a clean, lock-safe SQLite snapshot via VACUUM INTO (no WAL corruption)."""
        escaped = target_path.replace("'", "''")
        conn.execute(f"VACUUM INTO '{escaped}';")
