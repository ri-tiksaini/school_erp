"""SQLite connection factory enforcing WAL mode, foreign keys, and busy timeout."""

from __future__ import annotations

from pathlib import Path
import sqlite3

from config.defaults import DEFAULT_SQLITE_BUSY_TIMEOUT_MS


class ConnectionFactory:
    """Creates isolated SQLite connections so each QThread worker stays thread-safe."""

    def __init__(
        self,
        db_path: Path,
        *,
        busy_timeout_ms: int = DEFAULT_SQLITE_BUSY_TIMEOUT_MS,
    ) -> None:
        self.db_path = Path(db_path)
        self.busy_timeout_ms = busy_timeout_ms

    def open(self) -> sqlite3.Connection:
        """Open a configured SQLite connection with explicit transaction control."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=self.busy_timeout_ms / 1000.0,
            isolation_level=None,  # Explicit BEGIN IMMEDIATE / COMMIT / ROLLBACK
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute(f"PRAGMA busy_timeout = {int(self.busy_timeout_ms)};")
        return conn
