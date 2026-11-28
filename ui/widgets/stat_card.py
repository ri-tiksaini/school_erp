"""Reusable KPI metric card widget for DashboardView."""

from __future__ import annotations

from PyQt6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget


class StatCard(QFrame):
    """Displays a single school KPI with title, prominent figure, and muted subtitle."""

    def __init__(self, title: str, value: str = "0", subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet("QFrame { border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px; }")

        layout = QVBoxLayout(self)
        layout.setSpacing(4)

        self._title = QLabel(title, self)
        self._title.setStyleSheet("font-size: 12px; color: #64748b; border: none;")

        self._value = QLabel(value, self)
        self._value.setStyleSheet("font-size: 22px; font-weight: 700; border: none;")

        self._sub = QLabel(subtitle, self)
        self._sub.setStyleSheet("font-size: 11px; color: #64748b; border: none;")

        layout.addWidget(self._title)
        layout.addWidget(self._value)
        if subtitle:
            layout.addWidget(self._sub)

    def set_value(self, value: str, subtitle: str | None = None) -> None:
        self._value.setText(value)
        if subtitle is not None:
            self._sub.setText(subtitle)
