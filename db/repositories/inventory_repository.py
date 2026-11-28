"""SQLite repository for inventory items and audited stock movements."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso
from models.inventory import InventoryItem


def _row_to_item(r: sqlite3.Row) -> InventoryItem:
    return InventoryItem(
        id=int(r["id"]),
        item_code=str(r["item_code"]),
        name=str(r["name"]),
        category=str(r["category"]),
        unit=str(r["unit"]),
        quantity=int(r["quantity"]),
        min_stock=int(r["min_stock"]),
        unit_cost_paise=int(r["unit_cost_paise"]),
    )


class InventoryRepository:
    def insert_item(
        self,
        conn: sqlite3.Connection,
        *,
        item_code: str,
        name: str,
        category: str,
        unit: str,
        quantity: int,
        min_stock: int,
        unit_cost_paise: int,
    ) -> int:
        cur = conn.execute(
            """
            INSERT INTO inventory_items (
                item_code, name, category, unit, quantity, min_stock, unit_cost_paise, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (item_code, name, category, unit, quantity, min_stock, unit_cost_paise, utc_now_iso()),
        )
        return int(cur.lastrowid)

    def get_item(self, conn: sqlite3.Connection, item_id: int) -> InventoryItem | None:
        r = conn.execute("SELECT * FROM inventory_items WHERE id = ?;", (item_id,)).fetchone()
        return _row_to_item(r) if r is not None else None

    def list_items(self, conn: sqlite3.Connection) -> list[InventoryItem]:
        rows = conn.execute("SELECT * FROM inventory_items ORDER BY name ASC;").fetchall()
        return [_row_to_item(r) for r in rows]

    def adjust_quantity(
        self, conn: sqlite3.Connection, *, item_id: int, delta_qty: int, reason: str, user_id: int
    ) -> None:
        now = utc_now_iso()
        conn.execute(
            "UPDATE inventory_items SET quantity = quantity + ?, updated_at = ? WHERE id = ?;",
            (delta_qty, now, item_id),
        )
        conn.execute(
            """
            INSERT INTO inventory_movements (item_id, delta_qty, reason, moved_by_user_id, created_at)
            VALUES (?, ?, ?, ?, ?);
            """,
            (item_id, delta_qty, reason, user_id, now),
        )
    def delete_item(self, conn: sqlite3.Connection, item_id: int) -> bool:
        conn.execute("DELETE FROM inventory_movements WHERE item_id = ?;", (item_id,))
        cur = conn.execute("DELETE FROM inventory_items WHERE id = ?;", (item_id,))
        return cur.rowcount > 0
