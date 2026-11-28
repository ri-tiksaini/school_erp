"""Unit tests for WAL SQLite, migrations, append-only audit_log, and post-commit events."""

from __future__ import annotations

from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.events import EventBus
from db.engine import ConnectionFactory
from db.migrator import applied_migrations, run_migrations
from db.transaction import transaction


class TestTransactionAndMigrations(unittest.TestCase):
    """Verify transactional atomicity, WAL mode, audit immutability, and event timing."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test_school.db"
        self.db_factory = ConnectionFactory(self.db_path)
        self.bus = EventBus()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_wal_mode_and_idempotent_migrations(self) -> None:
        first_run = run_migrations(self.db_factory)
        self.assertIn("001_core_auth.sql", first_run)
        self.assertGreaterEqual(len(first_run), 1)

        second_run = run_migrations(self.db_factory)
        self.assertEqual(second_run, [])
        self.assertEqual(applied_migrations(self.db_factory), first_run)

        conn = self.db_factory.open()
        try:
            journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            foreign_keys = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
            self.assertEqual(str(journal_mode).lower(), "wal")
            self.assertEqual(foreign_keys, 1)
        finally:
            conn.close()

    def test_events_fire_only_after_commit(self) -> None:
        run_migrations(self.db_factory)
        observed: list[tuple[str, int]] = []

        def on_role_created(code: str) -> None:
            conn = self.db_factory.open()
            try:
                count = conn.execute(
                    "SELECT COUNT(*) FROM roles WHERE code = ?;", (code,)
                ).fetchone()[0]
                observed.append((code, int(count)))
            finally:
                conn.close()

        self.bus.on("role.created", on_role_created)

        with transaction(self.db_factory, self.bus) as tx:
            tx.conn.execute(
                "INSERT INTO roles (code, name, created_at) VALUES (?, ?, ?);",
                ("ADMIN", "Administrator", "2026-11-26T00:00:00Z"),
            )
            tx.after_commit("role.created", code="ADMIN")
            self.assertEqual(observed, [])

        self.assertEqual(observed, [("ADMIN", 1)])

    def test_rollback_suppresses_queued_events(self) -> None:
        run_migrations(self.db_factory)
        fired: list[str] = []
        self.bus.on("role.created", lambda code: fired.append(code))

        with self.assertRaises(RuntimeError):
            with transaction(self.db_factory, self.bus) as tx:
                tx.conn.execute(
                    "INSERT INTO roles (code, name, created_at) VALUES (?, ?, ?);",
                    ("TEACHER", "Teacher", "2026-11-26T00:00:00Z"),
                )
                tx.after_commit("role.created", code="TEACHER")
                raise RuntimeError("Simulated failure after queuing event")

        self.assertEqual(fired, [])
        conn = self.db_factory.open()
        try:
            count = conn.execute("SELECT COUNT(*) FROM roles;").fetchone()[0]
            self.assertEqual(count, 0)
        finally:
            conn.close()

    def test_audit_log_is_append_only(self) -> None:
        run_migrations(self.db_factory)
        with transaction(self.db_factory, self.bus) as tx:
            tx.conn.execute(
                """
                INSERT INTO audit_log (action, entity_type, entity_id, created_at)
                VALUES (?, ?, ?, ?);
                """,
                ("CREATE", "user", "1", "2026-11-26T00:00:00Z"),
            )

        with self.assertRaises(sqlite3.IntegrityError):
            with transaction(self.db_factory, self.bus) as tx:
                tx.conn.execute("UPDATE audit_log SET action = 'TAMPER' WHERE id = 1;")

        with self.assertRaises(sqlite3.IntegrityError):
            with transaction(self.db_factory, self.bus) as tx:
                tx.conn.execute("DELETE FROM audit_log WHERE id = 1;")


if __name__ == "__main__":
    unittest.main()
