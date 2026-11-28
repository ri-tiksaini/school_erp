"""Inventory stock item dataclass."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class InventoryItem:
    id: int
    item_code: str
    name: str
    category: str
    unit: str
    quantity: int
    min_stock: int
    unit_cost_paise: int
