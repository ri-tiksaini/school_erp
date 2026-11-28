"""Reusable pagination toolbar for navigating multi-page DataTable views."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QWidget


class PaginationBar(QWidget):
    """Provides page navigation buttons, page-size selector, and row count indicator."""

    page_changed = pyqtSignal(int)
    page_size_changed = pyqtSignal(int)

    def __init__(self, *, page_sizes: tuple[int, ...] = (25, 50, 100, 250), parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._page = 1
        self._total_pages = 1

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(6)

        self._summary_label = QLabel("0 rows", self)
        self._size_combo = QComboBox(self)
        for size in page_sizes:
            self._size_combo.addItem(f"{size} / page", size)
        self._size_combo.setCurrentIndex(1 if len(page_sizes) > 1 else 0)
        self._size_combo.currentIndexChanged.connect(self._on_size_changed)

        self._first_btn = QPushButton("«", self)
        self._prev_btn = QPushButton("‹ Prev", self)
        self._page_label = QLabel("Page 1 of 1", self)
        self._next_btn = QPushButton("Next ›", self)
        self._last_btn = QPushButton("»", self)

        for btn in (self._first_btn, self._prev_btn, self._next_btn, self._last_btn):
            btn.setProperty("secondary", True)

        self._first_btn.clicked.connect(lambda: self._emit_page(1))
        self._prev_btn.clicked.connect(lambda: self._emit_page(self._page - 1))
        self._next_btn.clicked.connect(lambda: self._emit_page(self._page + 1))
        self._last_btn.clicked.connect(lambda: self._emit_page(self._total_pages))

        layout.addWidget(self._summary_label)
        layout.addStretch(1)
        layout.addWidget(self._size_combo)
        layout.addWidget(self._first_btn)
        layout.addWidget(self._prev_btn)
        layout.addWidget(self._page_label)
        layout.addWidget(self._next_btn)
        layout.addWidget(self._last_btn)

    def update_state(self, *, page: int, total_pages: int, total_rows: int) -> None:
        """Synchronize labels and button enabled states from TableState."""
        self._page = page
        self._total_pages = max(1, total_pages)
        self._summary_label.setText(f"{total_rows:,} total rows")
        self._page_label.setText(f"Page {self._page} of {self._total_pages}")
        self._first_btn.setEnabled(self._page > 1)
        self._prev_btn.setEnabled(self._page > 1)
        self._next_btn.setEnabled(self._page < self._total_pages)
        self._last_btn.setEnabled(self._page < self._total_pages)

    def _emit_page(self, target: int) -> None:
        clamped = min(max(1, target), self._total_pages)
        if clamped != self._page:
            self.page_changed.emit(clamped)

    def _on_size_changed(self) -> None:
        size = self._size_combo.currentData()
        if isinstance(size, int):
            self.page_size_changed.emit(size)
