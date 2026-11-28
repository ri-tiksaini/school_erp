"""Loads and switches QSS desktop stylesheets without duplicating styling in views."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import sys as _sys

def _resolve_styles_dir() -> Path:
    if getattr(_sys, "frozen", False) and hasattr(_sys, "_MEIPASS"):
        cand = Path(str(getattr(_sys, "_MEIPASS"))) / "ui" / "styles"
        if cand.is_dir():
            return cand
    return Path(__file__).resolve().parent / "styles"

_STYLES_DIR = _resolve_styles_dir()


def load_stylesheet(theme_name: str = "light") -> str:
    """Read a QSS file from ui/styles/ by theme name."""
    name = "dark" if theme_name.lower() == "dark" else "light"
    return (_STYLES_DIR / f"{name}.qss").read_text(encoding="utf-8")


def apply_theme(app: Any, theme_name: str = "light") -> str:
    """Apply light or dark QSS stylesheet to the running QApplication."""
    resolved = "dark" if theme_name.lower() == "dark" else "light"
    app.setStyleSheet(load_stylesheet(resolved))
    return resolved
