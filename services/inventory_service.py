"""School stock and asset inventory tracking service."""

from __future__ import annotations

import sqlite3

from core.events import EventBus
from core.exceptions import ConflictError, NotFoundError, PermissionDenied, ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.inventory_repository import InventoryRepository
from db.transaction import transaction
from models.inventory import InventoryItem
from models.user import User
from security.input_sanitizer import sanitize_text
from services.audit_service import AuditService


class InventoryService:
    """Manages school stock items, audited stock-in/out movements, and low-stock alerts."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._repo = InventoryRepository()
        self._audit = AuditService(db_factory, bus)

    def _guard(self, actor: User | None) -> User:
        try:
            require(actor, Perm.INVENTORY_MANAGE)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor, permission=Perm.INVENTORY_MANAGE, entity_type="inventory"
            )
            raise
        assert actor is not None
        return actor

    def add_item(
        self,
        actor: User | None,
        *,
        item_code: str,
        name: str,
        category: str = "General",
        unit: str = "pcs",
        quantity: int = 0,
        min_stock: int = 5,
        unit_cost_paise: int = 0,
    ) -> InventoryItem:
        authed = self._guard(actor)
        code = sanitize_text(item_code, max_length=32).upper()
        clean_name = sanitize_text(name, max_length=120)
        if not code or not clean_name or quantity < 0:
            raise ValidationError("Item code, name, and non-negative quantity are required.")
        with transaction(self._db_factory, self._bus) as tx:
            try:
                item_id = self._repo.insert_item(
                    tx.conn,
                    item_code=code,
                    name=clean_name,
                    category=sanitize_text(category, max_length=60) or "General",
                    unit=sanitize_text(unit, max_length=20) or "pcs",
                    quantity=int(quantity),
                    min_stock=int(min_stock),
                    unit_cost_paise=int(unit_cost_paise),
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError(f"Inventory item code '{code}' already exists.") from exc
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="INVENTORY_ITEM_ADDED",
                entity_type="inventory_item",
                entity_id=str(item_id),
                after={"item_code": code, "quantity": quantity},
            )
            item = self._repo.get_item(tx.conn, item_id)
        assert item is not None
        return item

    def adjust_stock(
        self, actor: User | None, *, item_id: int, delta_qty: int, reason: str
    ) -> InventoryItem:
        authed = self._guard(actor)
        with transaction(self._db_factory, self._bus) as tx:
            item = self._repo.get_item(tx.conn, item_id)
            if item is None:
                raise NotFoundError(f"Inventory item {item_id} not found.")
            if item.quantity + delta_qty < 0:
                raise ValidationError(
                    f"Insufficient stock for '{item.name}': available {item.quantity}, requested {delta_qty}."
                )
            self._repo.adjust_quantity(
                tx.conn,
                item_id=item_id,
                delta_qty=int(delta_qty),
                reason=sanitize_text(reason, max_length=200),
                user_id=authed.id,
            )
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="INVENTORY_ADJUSTED",
                entity_type="inventory_item",
                entity_id=str(item_id),
                before={"quantity": item.quantity},
                after={"quantity": item.quantity + delta_qty},
                reason=reason,
            )
            updated = self._repo.get_item(tx.conn, item_id)
        assert updated is not None
        return updated

    def list_items(self, actor: User | None) -> list[InventoryItem]:
        self._guard(actor)
        conn = self._db_factory.open()
        try:
            return self._repo.list_items(conn)
        finally:
            conn.close()

    def low_stock_items(self, actor: User | None) -> list[InventoryItem]:
        return [i for i in self.list_items(actor) if i.quantity <= i.min_stock]
    def delete_item(self, actor: User | None, item_id: int) -> None:
        require(actor, Perm.INVENTORY_MANAGE)
        with transaction(self._db_factory, self._bus) as tx:
            if not self._repo.delete_item(tx.conn, item_id):
                raise ValidationError("Inventory item not found.")
            self._audit.record_in_tx(
                tx,
                user_id=actor.id if actor else None,
                action="INVENTORY_ITEM_DELETED",
                entity_type="inventory_item",
                entity_id=str(item_id),
            )
