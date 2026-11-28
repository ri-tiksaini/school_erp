"""Forward-only numbered SQL migration runner."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from pathlib import Path
import sqlite3

from db.engine import ConnectionFactory

_logger = logging.getLogger(__name__)
import sys as _sys

def _resolve_migrations_dir() -> Path:
    if getattr(_sys, "frozen", False) and hasattr(_sys, "_MEIPASS"):
        cand = Path(str(getattr(_sys, "_MEIPASS"))) / "db" / "migrations"
        if cand.is_dir():
            return cand
    return Path(__file__).resolve().parent / "migrations"

_DEFAULT_MIGRATIONS_DIR = _resolve_migrations_dir()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ensure_migrations_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL
        );
        """
    )


def applied_migrations(db_factory: ConnectionFactory) -> list[str]:
    """List migration filenames already recorded in the target database."""
    conn = db_factory.open()
    try:
        _ensure_migrations_table(conn)
        rows = conn.execute(
            "SELECT version FROM schema_migrations ORDER BY version ASC;"
        ).fetchall()
        return [str(row["version"]) for row in rows]
    finally:
        conn.close()


def run_migrations(
    db_factory: ConnectionFactory,
    migrations_dir: Path | None = None,
) -> list[str]:
    """Apply all unapplied *.sql migrations in sorted order and return newly applied names."""
    target_dir = migrations_dir or _DEFAULT_MIGRATIONS_DIR
    sql_files = sorted(target_dir.glob("*.sql"))
    newly_applied: list[str] = []

    conn = db_factory.open()
    try:
        _ensure_migrations_table(conn)
        existing = {
            str(row["version"])
            for row in conn.execute("SELECT version FROM schema_migrations;").fetchall()
        }

        for sql_file in sql_files:
            version = sql_file.name
            if version in existing:
                continue

            sql_script = sql_file.read_text(encoding="utf-8")
            _logger.info("Applying migration %s", version)
            try:
                conn.execute("BEGIN IMMEDIATE;")
                conn.executescript(sql_script)
                conn.execute(
                    "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?);",
                    (version, _utc_now_iso()),
                )
                if conn.in_transaction:
                    conn.execute("COMMIT;")
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK;")
                raise

            newly_applied.append(version)
            existing.add(version)

        return newly_applied
    finally:
        conn.close()
