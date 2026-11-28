"""Inline banner widget displaying typed service errors and confirmation notices."""

from __future__ import annotations

from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget


class MessageBar(QFrame):
    """Non-blocking inline status banner embedded in BaseView and LoginWindow."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("MessageBar")
        self.setVisible(False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)

        self._label = QLabel("", self)
        self._label.setWordWrap(True)

        self._close_btn = QPushButton("×", self)
        self._close_btn.setProperty("secondary", True)
        self._close_btn.setFixedWidth(28)
        self._close_btn.clicked.connect(self.clear_message)

        layout.addWidget(self._label, stretch=1)
        layout.addWidget(self._close_btn)

    def _show(self, level: str, text: str) -> None:
        self.setProperty("level", level)
        self.style().unpolish(self)
        self.style().polish(self)
        self._label.setText(text)
        self.setVisible(True)

    def show_error(self, text: str) -> None:
        """Display an error message from a caught AppError."""
        self._show("error", text)

    def show_success(self, text: str) -> None:
        """Display a confirmation banner after a completed write."""
        self._show("success", text)

    def show_info(self, text: str) -> None:
        """Display an informational notice."""
        self._show("info", text)

    def clear_message(self) -> None:
        """Hide the banner and clear its text."""
        self._label.setText("")
        self.setVisible(False)
