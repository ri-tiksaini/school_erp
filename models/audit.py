"""Append-only audit log entry model."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AuditEntry:
    """Immutable audit trail row recording who changed what and when."""

    id: int
    user_id: int | None
    action: str
    entity_type: str
    entity_id: str
    before_json: str | None
    after_json: str | None
    reason: str | None
    os_user: str
    hostname: str
    client_ip: str | None
    created_at: str
