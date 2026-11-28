"""Workhorse sortable, paginated QTableView widget used across 30+ ERP screens."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from PyQt6.QtCore import QModelIndex, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QStackedWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from ui.widgets.empty_state import EmptyState
from ui.widgets.pagination_bar import PaginationBar
from ui.widgets.table_model import ColumnSpec, TableState, create_qt_table_model


class DataTable(QWidget):
    """Combines debounced filter input, QTableView, EmptyState, and PaginationBar."""

    row_selected = pyqtSignal(dict)
    row_activated = pyqtSignal(dict)

    def __init__(
        self,
        columns: Sequence[ColumnSpec],
        *,
        page_size: int = 50,
        search_placeholder: str = "Filter rows...",
        empty_title: str = "No matching records",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.state = TableState(columns, page_size=page_size)
        self._model = create_qt_table_model(self.state, self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        filter_row = QHBoxLayout()
        self._search_input = QLineEdit(self)
        self._search_input.setPlaceholderText(search_placeholder)
        self._search_input.setClearButtonEnabled(True)
        filter_row.addWidget(self._search_input)
        layout.addLayout(filter_row)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(200)
        self._debounce.timeout.connect(self._apply_filter)
        self._search_input.textChanged.connect(lambda _: self._debounce.start())

        self._body_stack = QStackedWidget(self)
        self.setMinimumHeight(280)
        self._table = QTableView(self)
        self._table.setModel(self._model)
        self._table.setSortingEnabled(True)
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self._table.verticalHeader().setVisible(False)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.clicked.connect(self._on_clicked)
        self._table.doubleClicked.connect(self._on_double_clicked)

        self._empty_state = EmptyState(title=empty_title, parent=self)
        self._body_stack.addWidget(self._table)
        self._body_stack.addWidget(self._empty_state)
        layout.addWidget(self._body_stack, stretch=1)

        self._pagination = PaginationBar(parent=self)
        self._pagination.page_changed.connect(self._on_page_changed)
        self._pagination.page_size_changed.connect(self._on_page_size_changed)
        layout.addWidget(self._pagination)

        self._sync_ui()

    def set_rows(self, rows: Sequence[dict[str, Any]]) -> None:
        """Replace dataset and refresh table + pagination."""
        self.state.set_rows(rows)
        self._sync_ui()

    def filtered_rows(self) -> list[dict[str, Any]]:
        """Return all rows matching current filter and sort order for export workers."""
        return self.state.all_filtered_rows()

    def _apply_filter(self) -> None:
        self.state.set_filter(self._search_input.text())
        self._sync_ui()

    def _on_page_changed(self, page: int) -> None:
        self.state.set_page(page)
        self._sync_ui()

    def _on_page_size_changed(self, page_size: int) -> None:
        self.state.set_page_size(page_size)
        self._sync_ui()

    def _sync_ui(self) -> None:
        self._model.sync()
        self._pagination.update_state(
            page=self.state.page,
            total_pages=self.state.total_pages,
            total_rows=self.state.total_rows,
        )
        self._body_stack.setCurrentWidget(
            self._table if self.state.total_rows > 0 else self._empty_state
        )

    def _on_clicked(self, index: QModelIndex) -> None:
        row = self._model.row_at(index.row())
        if row is not None:
            self.row_selected.emit(row)

    def _on_double_clicked(self, index: QModelIndex) -> None:
        row = self._model.row_at(index.row())
        if row is not None:
            self.row_activated.emit(row)

    def selected_row(self) -> dict[str, Any] | None:
        """Return the currently selected row dictionary, or None if no row is selected."""
        idx = self._table.currentIndex()
        if not idx.isValid():
            return None
        return self._model.row_at(idx.row())
