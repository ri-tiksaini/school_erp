"""Reusable image file picker with thumbnail preview for student and staff photos."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget


class PhotoPicker(QWidget):
    """Lets users pick or clear a local PNG/JPG image with a live preview thumbnail."""

    photo_changed = pyqtSignal(object)

    def __init__(self, *, size: int = 84, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._selected: Path | None = None
        self._size = size

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self._preview = QLabel("No Photo", self)
        self._preview.setFixedSize(size, size)
        self._preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview.setStyleSheet("border: 1px dashed #94a3b8; border-radius: 6px; color: #64748b;")

        btn_col = QVBoxLayout()
        self._pick_btn = QPushButton("Choose Photo...", self)
        self._pick_btn.setProperty("secondary", True)
        self._clear_btn = QPushButton("Clear", self)
        self._clear_btn.setProperty("secondary", True)
        self._pick_btn.clicked.connect(self._on_pick)
        self._clear_btn.clicked.connect(self.clear_photo)

        btn_col.addWidget(self._pick_btn)
        btn_col.addWidget(self._clear_btn)
        btn_col.addStretch(1)

        layout.addWidget(self._preview)
        layout.addLayout(btn_col)

    def selected_path(self) -> Path | None:
        """Return the currently selected photo path, or None."""
        return self._selected

    def set_photo(self, path: Path | None) -> None:
        """Display a scaled thumbnail for an existing photo file."""
        self._selected = path
        if path is not None and path.exists():
            pixmap = QPixmap(str(path))
            if not pixmap.isNull():
                scaled = pixmap.scaled(
                    self._size,
                    self._size,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self._preview.setPixmap(scaled)
                self.photo_changed.emit(path)
                return
        self._preview.clear()
        self._preview.setText("No Photo")
        self.photo_changed.emit(None)

    def clear_photo(self) -> None:
        """Remove the currently chosen photo."""
        self.set_photo(None)

    def _on_pick(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Select Photo",
            "",
            "Images (*.png *.jpg *.jpeg *.webp)",
        )
        if filename:
            self.set_photo(Path(filename))
