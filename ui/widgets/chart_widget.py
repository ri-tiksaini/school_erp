"""Pure-PyQt6 QPainter bar chart widget (zero matplotlib or JS dependencies)."""

from __future__ import annotations

from collections.abc import Sequence

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPainter, QPaintEvent
from PyQt6.QtWidgets import QWidget


class BarChartWidget(QWidget):
    """Draws a crisp labeled bar chart using native Qt QPainter."""

    def __init__(self, *, title: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._title = title
        self._data: list[tuple[str, int]] = []
        self.setMinimumHeight(220)

    def set_data(self, series: Sequence[tuple[str, int]]) -> None:
        self._data = list(series)
        self.update()

    def paintEvent(self, event: QPaintEvent | None) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect()

        painter.setPen(QColor("#334155"))
        if self._title:
            painter.drawText(12, 20, self._title)

        if not self._data:
            painter.setPen(QColor("#64748b"))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "No chart data yet")
            return

        top_pad, bottom_pad, left_pad, right_pad = 34, 32, 20, 20
        plot_w = max(1, rect.width() - left_pad - right_pad)
        plot_h = max(1, rect.height() - top_pad - bottom_pad)
        max_val = max(1, max(v for _, v in self._data))
        count = len(self._data)
        slot_w = plot_w / count
        bar_w = max(12, int(slot_w * 0.6))

        for idx, (label, val) in enumerate(self._data):
            bar_h = int((val / max_val) * plot_h)
            x = int(left_pad + idx * slot_w + (slot_w - bar_w) / 2)
            y = top_pad + (plot_h - bar_h)
            painter.fillRect(x, y, bar_w, bar_h, QColor("#2563eb"))
            painter.setPen(QColor("#0f172a"))
            painter.drawText(x, y - 4, str(val))
            painter.setPen(QColor("#64748b"))
            painter.drawText(x, top_pad + plot_h + 16, label[:8])
