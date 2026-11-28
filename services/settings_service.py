"""RBAC-enforced application settings service."""

from __future__ import annotations

from typing import Any

from core.events import EventBus
from core.exceptions import PermissionDenied
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.settings_repository import SettingsRepository
from db.transaction import transaction
from models.user import User
from services.audit_service import AuditService


class SettingsService:
    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._repo = SettingsRepository()
        self._audit = AuditService(db_factory, bus)

    def _guard(self, actor: User | None) -> User:
        try:
            require(actor, Perm.SETTINGS_MANAGE)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor, permission=Perm.SETTINGS_MANAGE, entity_type="settings"
            )
            raise
        assert actor is not None
        return actor

    def get_all(self, actor: User | None) -> dict[str, Any]:
        self._guard(actor)
        conn = self._db_factory.open()
        try:
            return self._repo.list_all(conn)
        finally:
            conn.close()

    def set(self, actor: User | None, *, key: str, value: Any) -> None:
        authed = self._guard(actor)
        with transaction(self._db_factory, self._bus) as tx:
            before = self._repo.get(tx.conn, key)
            self._repo.set(tx.conn, key=key, value=value, user_id=authed.id)
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="SETTING_UPDATED",
                entity_type="app_settings",
                entity_id=key,
                before={"value": before},
                after={"value": value},
            )
