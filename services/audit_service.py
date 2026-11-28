"""Audit logging service enforcing append-only trail with local OS metadata."""

from __future__ import annotations

import getpass
import json
import socket
from typing import Any

from core.events import EventBus
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.audit_repository import AuditRepository
from db.transaction import Transaction, transaction
from models.audit import AuditEntry
from models.user import User


def _local_machine_meta() -> tuple[str, str]:
    try:
        os_user = getpass.getuser()
    except Exception:
        os_user = "unknown"
    try:
        hostname = socket.gethostname()
    except Exception:
        hostname = "unknown"
    return os_user, hostname


class AuditService:
    """Centralizes audit row writes inside transactions and standalone denial logging."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._repo = AuditRepository()

    def record_in_tx(
        self,
        tx: Transaction,
        *,
        user_id: int | None,
        action: str,
        entity_type: str,
        entity_id: str,
        before: dict[str, Any] | None = None,
        after: dict[str, Any] | None = None,
        reason: str | None = None,
        client_ip: str | None = None,
    ) -> int:
        """Write an audit entry atomically inside an existing service transaction."""
        os_user, hostname = _local_machine_meta()
        return self._repo.insert(
            tx.conn,
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            before_json=json.dumps(before, sort_keys=True) if before is not None else None,
            after_json=json.dumps(after, sort_keys=True) if after is not None else None,
            reason=reason,
            os_user=os_user,
            hostname=hostname,
            client_ip=client_ip,
        )

    def record_denial(
        self,
        *,
        actor: User | None,
        permission: str,
        entity_type: str,
        entity_id: str = "*",
        client_ip: str | None = None,
    ) -> int:
        """Persist a PERMISSION_DENIED row in its own transaction so rollbacks never erase it."""
        with transaction(self._db_factory, self._bus) as tx:
            return self.record_in_tx(
                tx,
                user_id=actor.id if actor is not None else None,
                action="PERMISSION_DENIED",
                entity_type=entity_type,
                entity_id=entity_id,
                after={"permission": permission, "actor": actor.username if actor else "anonymous"},
                reason=f"Denied missing permission {permission}",
                client_ip=client_ip,
            )

    def list_recent(self, actor: User | None, *, limit: int = 100) -> list[AuditEntry]:
        """Return recent audit entries only for authorized reviewers."""
        try:
            require(actor, Perm.AUDIT_VIEW)
        except Exception:
            self.record_denial(actor=actor, permission=Perm.AUDIT_VIEW, entity_type="audit_log")
            raise
        conn = self._db_factory.open()
        try:
            return self._repo.list_recent(conn, limit=limit)
        finally:
            conn.close()
