"""Global Ctrl+K lookup modal supporting sub-50ms FTS5 search and USB barcode scan."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QDialog, QLabel, QVBoxLayout, QWidget

from core.context import AppContext
from core.exceptions import AppError
from models.search import SearchHit
from services.search_service import SearchService
from ui.widgets.lookup_popup import LookupPopup
from ui.widgets.message_bar import MessageBar
from ui.widgets.search_bar import SearchBar


class QuickLookupDialog(QDialog):
    """Keyboard-first Ctrl+K lookup showing recent items, FTS5 matches, and barcode jumps."""

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._search = SearchService(ctx.db_factory, ctx.bus)
        self.selected_hit: SearchHit | None = None

        self.setWindowTitle("Quick Lookup (Ctrl+K)")
        self.resize(580, 400)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        self.message_bar = MessageBar(self)
        layout.addWidget(self.message_bar)

        self._search_bar = SearchBar(
            placeholder="Type 3+ chars (name, admission no, phone) or scan ID card barcode...",
            debounce_ms=120,
            parent=self,
        )
        self._search_bar.query_changed.connect(self._on_query_changed)
        self._search_bar.scan_submitted.connect(self._on_scan_submitted)
        layout.addWidget(self._search_bar)

        self._section_label = QLabel("Recent Lookups", self)
        self._section_label.setStyleSheet("font-size: 11px; color: #64748b; font-weight: 600;")
        layout.addWidget(self._section_label)

        self._results = LookupPopup(self)
        self._results.hit_selected.connect(self._accept_hit)
        layout.addWidget(self._results, stretch=1)

        self._load_recent()
        self._search_bar.setFocus()

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def _load_recent(self) -> None:
        self._section_label.setText("Recent Lookups")
        try:
            recent = self._search.recent(self._actor(), limit=15)
        except AppError as exc:
            self.message_bar.show_error(exc.message)
            return
        self._results.set_hits(recent)

    def _on_query_changed(self, query: str) -> None:
        self.message_bar.clear_message()
        if not query:
            self._load_recent()
            return
        try:
            hits = self._search.quick(self._actor(), query, limit=15)
        except AppError as exc:
            self.message_bar.show_error(exc.message)
            return
        self._section_label.setText(f"Search Results ({len(hits)})")
        self._results.set_hits(hits)

    def _on_scan_submitted(self, text: str) -> None:
        """Handle Enter key: try exact barcode/ID match first, otherwise open highlighted hit."""
        if not text:
            return
        try:
            exact_hit = self._search.exact(self._actor(), text)
        except AppError as exc:
            self.message_bar.show_error(exc.message)
            return

        if exact_hit is not None:
            self._accept_hit(exact_hit)
            return

        current = self._results.current_hit()
        if current is not None:
            self._accept_hit(current)
        else:
            self.message_bar.show_info(f"No match found for '{text}'.")

    def _accept_hit(self, hit: SearchHit) -> None:
        try:
            self._search.remember(self._actor(), hit)
        except AppError:
            pass
        self.selected_hit = hit
        self.accept()

    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        """Allow Up/Down arrows from the search bar to move selection in the results list."""
        if event is not None and event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            count = self._results.count()
            if count > 0:
                delta = 1 if event.key() == Qt.Key.Key_Down else -1
                next_row = (self._results.currentRow() + delta) % count
                self._results.setCurrentRow(next_row)
                return
        super().keyPressEvent(event)
