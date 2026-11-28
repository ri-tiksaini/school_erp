"""Debounced search input with instant Enter/USB-barcode scan signal."""

from __future__ import annotations

from PyQt6.QtCore import QTimer, pyqtSignal
from PyQt6.QtWidgets import QLineEdit, QWidget


class SearchBar(QLineEdit):
    """Emits debounced query updates while allowing instant Enter submit for barcode scanners."""

    query_changed = pyqtSignal(str)
    scan_submitted = pyqtSignal(str)

    def __init__(
        self,
        *,
        placeholder: str = "Search by ID, name, or phone (or scan barcode)...",
        debounce_ms: int = 200,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setPlaceholderText(placeholder)
        self.setClearButtonEnabled(True)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(debounce_ms)
        self._timer.timeout.connect(lambda: self.query_changed.emit(self.text().strip()))

        self.textChanged.connect(lambda _: self._timer.start())
        self.returnPressed.connect(self._on_return_pressed)

    def _on_return_pressed(self) -> None:
        self._timer.stop()
        self.scan_submitted.emit(self.text().strip())
