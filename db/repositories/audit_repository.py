"""Append-only SQLite repository for the audit_log table."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso
from models.audit import AuditEntry


class AuditRepository:
    """Handles inserts and read-only queries against audit_log (never update/delete)."""

    def insert(
        self,
        conn: sqlite3.Connection,
        *,
        user_id: int | None,
        action: str,
        entity_type: str,
        entity_id: str,
        before_json: str | None = None,
        after_json: str | None = None,
        reason: str | None = None,
        os_user: str = "",
        hostname: str = "",
        client_ip: str | None = None,
    ) -> int:
        """Append an immutable audit record inside the caller's transaction."""
        cur = conn.execute(
            """
            INSERT INTO audit_log (
                user_id, action, entity_type, entity_id,
                before_json, after_json, reason,
                os_user, hostname, client_ip, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                user_id,
                action,
                entity_type,
                entity_id,
                before_json,
                after_json,
                reason,
                os_user,
                hostname,
                client_ip,
                utc_now_iso(),
            ),
        )
        return int(cur.lastrowid)

    def list_recent(self, conn: sqlite3.Connection, *, limit: int = 100) -> list[AuditEntry]:
        """Fetch recent audit entries newest-first for administrative review."""
        rows = conn.execute(
            """
            SELECT id, user_id, action, entity_type, entity_id,
                   before_json, after_json, reason,
                   os_user, hostname, client_ip, created_at
            FROM audit_log
            ORDER BY id DESC
            LIMIT ?;
            """,
            (int(limit),),
        ).fetchall()
        return [
            AuditEntry(
                id=int(r["id"]),
                user_id=int(r["user_id"]) if r["user_id"] is not None else None,
                action=str(r["action"]),
                entity_type=str(r["entity_type"]),
                entity_id=str(r["entity_id"]),
                before_json=r["before_json"],
                after_json=r["after_json"],
                reason=r["reason"],
                os_user=str(r["os_user"]),
                hostname=str(r["hostname"]),
                client_ip=r["client_ip"],
                created_at=str(r["created_at"]),
            )
            for r in rows
        ]
