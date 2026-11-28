"""Translucent loading overlay shown over views while background workers run."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel, QProgressBar, QVBoxLayout, QWidget


class LoadingOverlay(QWidget):
    """Blocks duplicate clicks and shows live progress during QThread tasks."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("background-color: rgba(15, 23, 42, 165); border-radius: 6px;")
        self.setVisible(False)

        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(10)

        self._label = QLabel("Working...", self)
        self._label.setStyleSheet("color: #ffffff; font-size: 14px; font-weight: 600; background: transparent;")
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._bar = QProgressBar(self)
        self._bar.setFixedWidth(280)
        self._bar.setRange(0, 100)
        self._bar.setValue(0)

        layout.addWidget(self._label)
        layout.addWidget(self._bar, alignment=Qt.AlignmentFlag.AlignCenter)

    def show_loading(self, message: str = "Working...") -> None:
        """Resize to cover parent widget and show indeterminate or 0% progress."""
        if self.parentWidget() is not None:
            self.setGeometry(self.parentWidget().rect())
        self._label.setText(message)
        self._bar.setValue(0)
        self.raise_()
        self.setVisible(True)

    def update_progress(self, percent: int, message: str = "") -> None:
        """Update progress bar percentage and status message from worker signals."""
        self._bar.setValue(min(max(0, percent), 100))
        if message:
            self._label.setText(message)

    def hide_loading(self) -> None:
        """Hide the overlay once the worker completes or errors."""
        self.setVisible(False)
