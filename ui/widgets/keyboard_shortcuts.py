"""Centralized global keyboard shortcut registration for keyboard-first navigation."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import QWidget


def register_global_shortcuts(
    window: QWidget,
    *,
    on_quick_lookup: Callable[[], None],
    on_refresh: Callable[[], None],
    on_toggle_fullscreen: Callable[[], None] | None = None,
) -> list[QShortcut]:
    """Bind Ctrl+K (quick lookup), F5 (refresh), and F11 (full screen) on the main window."""
    shortcuts: list[QShortcut] = []

    lookup_sc = QShortcut(QKeySequence("Ctrl+K"), window)
    lookup_sc.activated.connect(on_quick_lookup)
    shortcuts.append(lookup_sc)

    refresh_sc = QShortcut(QKeySequence("F5"), window)
    refresh_sc.activated.connect(on_refresh)
    shortcuts.append(refresh_sc)

    if on_toggle_fullscreen is not None:
        fs_sc = QShortcut(QKeySequence("F11"), window)
        fs_sc.activated.connect(on_toggle_fullscreen)
        shortcuts.append(fs_sc)

    return shortcuts
