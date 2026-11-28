"""Shared screen base class providing title, toolbar, MessageBar, scrollable body, and error handling."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.context import AppContext
from core.exceptions import AppError
from ui.widgets.message_bar import MessageBar

T = TypeVar("T")


class BaseView(QWidget):
    """Standardizes layout, permission gating, scrollable content, and centralized AppError display."""

    view_title: str = "Untitled"
    breadcrumb: str = "Home"
    required_perm: str | None = None

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx

        self._root_layout = QVBoxLayout(self)
        self._root_layout.setContentsMargins(20, 14, 20, 14)
        self._root_layout.setSpacing(10)

        header_row = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)

        self._breadcrumb_label = QLabel(self.breadcrumb, self)
        self._breadcrumb_label.setStyleSheet("font-size: 11px; color: #64748b;")
        self._title_label = QLabel(self.view_title, self)
        self._title_label.setStyleSheet("font-size: 20px; font-weight: 700;")

        title_box.addWidget(self._breadcrumb_label)
        title_box.addWidget(self._title_label)

        self.toolbar_layout = QHBoxLayout()
        self.toolbar_layout.setSpacing(8)

        header_row.addLayout(title_box, stretch=1)
        header_row.addLayout(self.toolbar_layout)

        self.message_bar = MessageBar(self)

        # Wrap all screen content in a responsive scroll area so smaller windows never clip bottom controls.
        self._scroll_area = QScrollArea(self)
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        self._scroll_body = QWidget(self._scroll_area)
        self.content_layout = QVBoxLayout(self._scroll_body)
        self.content_layout.setContentsMargins(0, 0, 6, 8)
        self.content_layout.setSpacing(10)
        self._scroll_area.setWidget(self._scroll_body)

        self._root_layout.addLayout(header_row)
        self._root_layout.addWidget(self.message_bar)
        self._root_layout.addWidget(self._scroll_area, stretch=1)

    def run_service(self, fn: Callable[..., T], *args: object, **kwargs: object) -> T | None:
        """Invoke a service call and surface typed AppError exceptions in MessageBar."""
        if self.ctx.session is not None:
            self.ctx.session.touch()
        try:
            return fn(*args, **kwargs)
        except AppError as exc:
            self.message_bar.show_error(exc.message)
            return None

    def on_show(self) -> None:
        """Called by AppWindow whenever this screen becomes visible."""
        self.message_bar.clear_message()
        self.refresh()

    def refresh(self) -> None:
        """Reload view data from services; overridden by concrete views."""
