"""Ranked result list widget rendering SearchHit records cleanly."""

from __future__ import annotations

from collections.abc import Sequence

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QListWidget, QListWidgetItem, QWidget

from models.search import SearchHit


class LookupPopup(QListWidget):
    """Displays ranked SearchHit entries with double-click and keyboard selection."""

    hit_selected = pyqtSignal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._hits: list[SearchHit] = []
        self.itemActivated.connect(self._emit_current)
        self.itemDoubleClicked.connect(self._emit_current)

    def set_hits(self, hits: Sequence[SearchHit]) -> None:
        """Replace displayed hits and highlight the top match."""
        self.clear()
        self._hits = list(hits)
        for hit in self._hits:
            badge = hit.entity_type.upper()
            extra = f" — {hit.subtitle}" if hit.subtitle else ""
            item = QListWidgetItem(f"[{badge}] {hit.identifier} | {hit.title}{extra}")
            self.addItem(item)
        if self._hits:
            self.setCurrentRow(0)

    def current_hit(self) -> SearchHit | None:
        """Return the currently highlighted SearchHit, or None."""
        row = self.currentRow()
        if 0 <= row < len(self._hits):
            return self._hits[row]
        return None

    def _emit_current(self, *_args: object) -> None:
        hit = self.current_hit()
        if hit is not None:
            self.hit_selected.emit(hit)
