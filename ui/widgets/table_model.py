"""Sortable, paginated table state (pure Python) plus QAbstractTableModel adapter."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class ColumnSpec:
    """Describes one column in DataTable and GenericTableModel."""

    key: str
    header: str
    formatter: Callable[[Any], str] | None = None
    sort_key: Callable[[dict[str, Any]], Any] | None = None
    alignment: str = "left"  # "left", "right", "center"


class TableState:
    """Pure-Python filtering, sorting, and pagination engine for large tables (5,000+ rows)."""

    def __init__(self, columns: Sequence[ColumnSpec], *, page_size: int = 50) -> None:
        self.columns: tuple[ColumnSpec, ...] = tuple(columns)
        self._all_rows: list[dict[str, Any]] = []
        self._filtered_rows: list[dict[str, Any]] = []
        self._filter_text: str = ""
        self._sort_col: int | None = None
        self._sort_desc: bool = False
        self._page_size: int = max(1, page_size)
        self._page: int = 1

    def set_rows(self, rows: Sequence[dict[str, Any]]) -> None:
        """Load a new dataset and reapply active search/sort state."""
        self._all_rows = list(rows)
        self._page = 1
        self._recompute()

    def set_filter(self, query: str) -> None:
        """Filter rows case-insensitively across all visible column values."""
        self._filter_text = query.strip().lower()
        self._page = 1
        self._recompute()

    def sort_by(self, column_index: int, *, descending: bool = False) -> None:
        """Sort filtered rows by the requested column index."""
        if 0 <= column_index < len(self.columns):
            self._sort_col = column_index
            self._sort_desc = descending
            self._page = 1
            self._recompute()

    def set_page_size(self, page_size: int) -> None:
        """Update rows per page and reset to page 1."""
        self._page_size = max(1, page_size)
        self._page = 1

    def set_page(self, page: int) -> None:
        """Move to a clamped 1-indexed page number."""
        self._page = min(max(1, page), self.total_pages)

    @property
    def page(self) -> int:
        return self._page

    @property
    def page_size(self) -> int:
        return self._page_size

    @property
    def total_rows(self) -> int:
        return len(self._filtered_rows)

    @property
    def total_pages(self) -> int:
        if not self._filtered_rows:
            return 1
        return max(1, (len(self._filtered_rows) + self._page_size - 1) // self._page_size)

    def page_rows(self) -> list[dict[str, Any]]:
        """Return only the current page slice so QTableView renders instantaneously."""
        start = (self._page - 1) * self._page_size
        end = start + self._page_size
        return self._filtered_rows[start:end]

    def all_filtered_rows(self) -> list[dict[str, Any]]:
        """Return all rows matching the current filter and sort order (for exports)."""
        return list(self._filtered_rows)

    def format_cell(self, row: dict[str, Any], col_index: int) -> str:
        """Format a single cell value using the column's optional formatter."""
        col = self.columns[col_index]
        raw = row.get(col.key)
        if col.formatter is not None:
            return col.formatter(raw)
        return "" if raw is None else str(raw)

    def _recompute(self) -> None:
        if not self._filter_text:
            rows = list(self._all_rows)
        else:
            needle = self._filter_text
            keys = [c.key for c in self.columns]
            rows = [
                r
                for r in self._all_rows
                if any(needle in str(r.get(k, "")).lower() for k in keys)
            ]

        if self._sort_col is not None:
            col = self.columns[self._sort_col]
            key_fn = col.sort_key or (lambda r: (r.get(col.key) is None, r.get(col.key)))
            rows.sort(key=key_fn, reverse=self._sort_desc)

        self._filtered_rows = rows
        self._page = min(self._page, self.total_pages)


def create_qt_table_model(state: TableState, parent: Any | None = None) -> Any:
    """Create a PyQt6 QAbstractTableModel bound to a TableState instance."""
    from PyQt6.QtCore import QAbstractTableModel, QModelIndex, Qt

    class GenericTableModel(QAbstractTableModel):
        """Qt model adapter exposing the current TableState page to QTableView."""

        def __init__(self, table_state: TableState, parent_obj: Any | None = None) -> None:
            super().__init__(parent_obj)
            self.state = table_state
            self._visible_rows: list[dict[str, Any]] = table_state.page_rows()

        def sync(self) -> None:
            """Refresh the view cleanly after filtering, sorting, or page navigation."""
            self.beginResetModel()
            self._visible_rows = self.state.page_rows()
            self.endResetModel()

        def rowCount(self, parent_index: QModelIndex = QModelIndex()) -> int:
            if parent_index.isValid():
                return 0
            return len(self._visible_rows)

        def columnCount(self, parent_index: QModelIndex = QModelIndex()) -> int:
            if parent_index.isValid():
                return 0
            return len(self.state.columns)

        def headerData(
            self,
            section: int,
            orientation: Qt.Orientation,
            role: int = Qt.ItemDataRole.DisplayRole,
        ) -> Any:
            if role != Qt.ItemDataRole.DisplayRole:
                return None
            if orientation == Qt.Orientation.Horizontal and 0 <= section < len(self.state.columns):
                return self.state.columns[section].header
            return str(section + 1)

        def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
            if not index.isValid():
                return None
            row = self._visible_rows[index.row()]
            col = self.state.columns[index.column()]
            if role == Qt.ItemDataRole.DisplayRole:
                return self.state.format_cell(row, index.column())
            if role == Qt.ItemDataRole.TextAlignmentRole:
                if col.alignment == "right":
                    return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if col.alignment == "center":
                    return int(Qt.AlignmentFlag.AlignCenter)
                return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            return None

        def sort(
            self,
            column: int,
            order: Qt.SortOrder = Qt.SortOrder.AscendingOrder,
        ) -> None:
            self.state.sort_by(column, descending=(order == Qt.SortOrder.DescendingOrder))
            self.sync()

        def row_at(self, row_index: int) -> dict[str, Any] | None:
            if 0 <= row_index < len(self._visible_rows):
                return self._visible_rows[row_index]
            return None

    return GenericTableModel(state, parent)
