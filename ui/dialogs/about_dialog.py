"""About dialog and keyboard shortcut cheat sheet."""

from __future__ import annotations

from PyQt6.QtWidgets import QDialog, QLabel, QPushButton, QVBoxLayout, QWidget

from core.context import AppContext


class AboutDialog(QDialog):
    """Displays version info, database details, and keyboard shortcut cheat sheet."""

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"About {ctx.config.app_name}")
        self.setMinimumWidth(440)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)

        title = QLabel(f"{ctx.config.app_name} v{ctx.config.app_version}", self)
        title.setStyleSheet("font-size: 18px; font-weight: 700;")
        layout.addWidget(title)

        details = QLabel(
            f"Offline-first Python 3.11+ / PyQt6 / SQLite WAL School Management System.<br>"
            f"Database: <b>{ctx.config.db_path}</b><br><br>"
            f"<b>Keyboard Shortcuts</b><br>"
            f"• <b>Ctrl+K</b> — Global Quick Lookup & USB Barcode Scan<br>"
            f"• <b>F5</b> — Refresh current screen<br>"
            f"• <b>P / A / L / E</b> — Mark Present/Absent/Late/Excused in Attendance Grid<br>"
            f"• <b>Esc</b> — Close active modal dialog",
            self,
        )
        details.setWordWrap(True)
        layout.addWidget(details)

        close_btn = QPushButton("Close", self)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)
