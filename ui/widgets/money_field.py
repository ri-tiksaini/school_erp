"""Validated currency input widget converting rupee text directly into integer paise."""

from __future__ import annotations

from PyQt6.QtGui import QFocusEvent
from PyQt6.QtWidgets import QLineEdit, QWidget

from core.exceptions import ValidationError
from utils.money import format_inr, to_paise


class MoneyField(QLineEdit):
    """Enforces integer-paise money discipline right at the form input boundary."""

    def __init__(self, *, initial_paise: int = 0, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setPlaceholderText("0.00")
        self.set_paise(initial_paise)

    def set_paise(self, paise: int) -> None:
        """Display an integer-paise value formatted as Indian rupees."""
        self.setText(format_inr(paise))

    def paise(self) -> int:
        """Parse current field text into exact integer paise or raise ValidationError."""
        raw = self.text().strip()
        if not raw:
            return 0
        return to_paise(raw)

    def focusOutEvent(self, event: QFocusEvent | None) -> None:
        """Normalize valid amounts to ₹ formatting when the user tabs away."""
        super().focusOutEvent(event)
        try:
            self.set_paise(self.paise())
        except ValidationError:
            pass
