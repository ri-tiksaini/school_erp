"""Transactional gap-free sequence allocator backed by the sequences table."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso


class SequenceRepository:
    """Allocates single or contiguous blocks of sequence numbers inside BEGIN IMMEDIATE."""

    def next_block(
        self,
        conn: sqlite3.Connection,
        *,
        seq_key: str,
        fiscal_year: str,
        count: int = 1,
    ) -> tuple[int, int]:
        """Reserve [start, end] inclusive sequence values atomically for single or bulk inserts."""
        if count <= 0:
            raise ValueError("count must be positive")
        now = utc_now_iso()
        conn.execute(
            """
            INSERT INTO sequences (seq_key, fiscal_year, last_value, updated_at)
            VALUES (?, ?, 0, ?)
            ON CONFLICT(seq_key, fiscal_year) DO NOTHING;
            """,
            (seq_key, fiscal_year, now),
        )
        row = conn.execute(
            "SELECT last_value FROM sequences WHERE seq_key = ? AND fiscal_year = ?;",
            (seq_key, fiscal_year),
        ).fetchone()
        start = int(row["last_value"]) + 1
        end = start + count - 1
        conn.execute(
            """
            UPDATE sequences
            SET last_value = ?, updated_at = ?
            WHERE seq_key = ? AND fiscal_year = ?;
            """,
            (end, now, seq_key, fiscal_year),
        )
        return start, end
