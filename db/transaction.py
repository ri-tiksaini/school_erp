"""BEGIN IMMEDIATE transaction manager with post-commit event dispatch."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import sqlite3
from typing import Any

from core.events import EventBus
from db.engine import ConnectionFactory


class Transaction:
    """Wraps an active SQLite write transaction and buffers events until commit."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self._pending_events: list[tuple[str, dict[str, Any]]] = []

    def after_commit(self, event_name: str, **payload: Any) -> None:
        """Queue an event to fire only if the surrounding transaction commits."""
        self._pending_events.append((event_name, payload))

    def drain_events(self) -> list[tuple[str, dict[str, Any]]]:
        """Return and clear queued post-commit events."""
        events = list(self._pending_events)
        self._pending_events.clear()
        return events


@contextmanager
def transaction(
    db_factory: ConnectionFactory,
    bus: EventBus | None = None,
) -> Iterator[Transaction]:
    """Run an atomic BEGIN IMMEDIATE write transaction and emit events post-commit."""
    conn = db_factory.open()
    tx = Transaction(conn)
    committed = False
    try:
        conn.execute("BEGIN IMMEDIATE;")
        yield tx
        conn.execute("COMMIT;")
        committed = True
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        tx.drain_events()
        raise
    finally:
        conn.close()

    if committed and bus is not None:
        for event_name, payload in tx.drain_events():
            bus.emit(event_name, **payload)
