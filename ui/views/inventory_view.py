"""Inventory items, stock adjustment, and low-stock alert screen."""

from __future__ import annotations

from PyQt6.QtWidgets import QInputDialog, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm
from services.inventory_service import InventoryService
from ui.views.base_view import BaseView
from ui.widgets.confirm_dialog import confirm_action
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec


class InventoryView(BaseView):
    view_title = "Inventory & Stock"
    breadcrumb = "Operations / Inventory"
    required_perm = Perm.INVENTORY_MANAGE

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._inv = InventoryService(ctx.db_factory, ctx.bus)

        add_btn = QPushButton("+ Add Item", self)
        add_btn.clicked.connect(self._on_add_item)
        adj_btn = QPushButton("Adjust Stock (+/-)", self)
        adj_btn.setProperty("secondary", True)
        adj_btn.clicked.connect(self._on_adjust_stock)
        del_btn = QPushButton("Delete Selected", self)
        del_btn.setProperty("danger", True)
        del_btn.clicked.connect(self._on_delete_item)
        self.toolbar_layout.addWidget(add_btn)
        self.toolbar_layout.addWidget(adj_btn)
        self.toolbar_layout.addWidget(del_btn)

        self._table = DataTable(
            (
                ColumnSpec("sku", "SKU"),
                ColumnSpec("name", "Item Name"),
                ColumnSpec("category", "Category"),
                ColumnSpec("qty", "On Hand", alignment="right"),
                ColumnSpec("min_stock", "Min Stock", alignment="right"),
                ColumnSpec("alert", "Status", alignment="center"),
            ),
            page_size=50,
            empty_title="No inventory items configured",
            parent=self,
        )
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        items = self.run_service(self._inv.list_items, self._actor())
        if items is None:
            return
        self._table.set_rows(
            [
                {
                    "id": i.id,
                    "sku": i.item_code,
                    "name": i.name,
                    "category": i.category,
                    "qty": i.quantity,
                    "min_stock": i.min_stock,
                    "alert": "LOW STOCK" if i.quantity <= i.min_stock else "OK",
                }
                for i in items
            ]
        )

    def _on_add_item(self) -> None:
        sku, ok = QInputDialog.getText(self, "Add Inventory Item", "SKU (e.g. LAB-01):")
        if not ok or not sku.strip():
            return
        name, ok2 = QInputDialog.getText(self, "Add Inventory Item", "Item name:")
        if not ok2 or not name.strip():
            return
        qty, ok3 = QInputDialog.getInt(self, "Initial Qty", "Quantity on hand:", 10, 0, 100000)
        if not ok3:
            return
        min_s, ok4 = QInputDialog.getInt(self, "Min Stock", "Low-stock alert threshold:", 5, 0, 100000)
        if not ok4:
            return
        created = self.run_service(
            self._inv.add_item, self._actor(), item_code=sku, name=name, quantity=qty, min_stock=min_s
        )
        if created is not None:
            self.message_bar.show_success(f"Added item '{created.name}'.")
            self.refresh()

    def _on_adjust_stock(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select an inventory item first.")
            return
        delta, ok = QInputDialog.getInt(
            self, "Adjust Stock", f"Change quantity for {row['name']} (use negative for issue):", 1, -10000, 10000
        )
        if not ok or delta == 0:
            return
        reason, ok2 = QInputDialog.getText(self, "Reason", "Movement note:", text="Stock adjustment")
        if not ok2:
            return
        updated = self.run_service(
            self._inv.adjust_stock, self._actor(), item_id=int(row["id"]), delta_qty=delta, reason=reason
        )
        if updated is not None:
            self.message_bar.show_success(f"Updated stock for {updated.name}: now {updated.quantity}.")
            self.refresh()

    def _on_delete_item(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select an inventory item to delete.")
            return
        if not confirm_action(
            self,
            title="Delete Inventory Item",
            message=f"Delete inventory item '{row['name']}' (SKU: {row['sku']}) and its movement history?",
            confirm_label="Delete",
        ):
            return
        self.run_service(self._inv.delete_item, self._actor(), int(row["id"]))
        if not self.message_bar.isVisible():
            self.message_bar.show_success("Inventory item deleted.")
            self.refresh()
