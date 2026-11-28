"""Friendly empty-state placeholder rendered when a view or table has no matching rows."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget


class EmptyState(QWidget):
    """Displays an actionable message instead of a blank white grid."""

    def __init__(
        self,
        title: str = "No records found",
        subtitle: str = "Try adjusting your filters or create a new record.",
        *,
        action_label: str | None = None,
        on_action: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(6)

        title_lbl = QLabel(title, self)
        title_lbl.setStyleSheet("font-size: 16px; font-weight: 700;")
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        sub_lbl = QLabel(subtitle, self)
        sub_lbl.setStyleSheet("color: #64748b;")
        sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(title_lbl)
        layout.addWidget(sub_lbl)

        if action_label and on_action is not None:
            btn = QPushButton(action_label, self)
            btn.clicked.connect(on_action)
            layout.addWidget(btn, alignment=Qt.AlignmentFlag.AlignCenter)
