"""Declarative form generator building consistent validated QFormLayout screens."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QLineEdit,
    QSpinBox,
    QTextEdit,
    QWidget,
)

from core.exceptions import ValidationError
from ui.widgets.money_field import MoneyField


@dataclass(frozen=True, slots=True)
class FieldSpec:
    """Schema entry describing one input row in FormBuilder."""

    name: str
    label: str
    kind: str = "text"  # "text", "int", "money", "combo", "checkbox", "multiline"
    required: bool = False
    options: tuple[tuple[str, Any], ...] = ()
    placeholder: str = ""
    default: Any = None


class FormBuilder(QWidget):
    """Builds a QFormLayout from FieldSpecs and extracts validated plain dicts."""

    def __init__(self, fields: Sequence[FieldSpec], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._specs = list(fields)
        self._widgets: dict[str, QWidget] = {}

        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(8)

        for spec in self._specs:
            widget = self._create_widget(spec)
            self._widgets[spec.name] = widget
            label_text = f"{spec.label} *:" if spec.required else f"{spec.label}:"
            form.addRow(label_text, widget)

    def _create_widget(self, spec: FieldSpec) -> QWidget:
        if spec.kind == "money":
            return MoneyField(initial_paise=int(spec.default or 0), parent=self)
        if spec.kind == "int":
            spin = QSpinBox(self)
            spin.setRange(-1_000_000, 1_000_000)
            if spec.default is not None:
                spin.setValue(int(spec.default))
            return spin
        if spec.kind == "combo":
            combo = QComboBox(self)
            for label, value in spec.options:
                combo.addItem(label, value)
            return combo
        if spec.kind == "checkbox":
            chk = QCheckBox(self)
            chk.setChecked(bool(spec.default))
            return chk
        if spec.kind == "multiline":
            edit = QTextEdit(self)
            edit.setPlaceholderText(spec.placeholder)
            edit.setFixedHeight(72)
            if spec.default:
                edit.setPlainText(str(spec.default))
            return edit

        line = QLineEdit(self)
        line.setPlaceholderText(spec.placeholder)
        if spec.default is not None:
            line.setText(str(spec.default))
        return line

    def values(self) -> dict[str, Any]:
        """Validate required fields and return a plain dictionary of typed values."""
        result: dict[str, Any] = {}
        for spec in self._specs:
            widget = self._widgets[spec.name]
            if isinstance(widget, MoneyField):
                val: Any = widget.paise()
                if spec.required and val <= 0:
                    raise ValidationError(f"{spec.label} must be greater than zero.", field=spec.name)
            elif isinstance(widget, QSpinBox):
                val = widget.value()
            elif isinstance(widget, QComboBox):
                val = widget.currentData()
                if spec.required and val is None:
                    raise ValidationError(f"{spec.label} is required.", field=spec.name)
            elif isinstance(widget, QCheckBox):
                val = widget.isChecked()
            elif isinstance(widget, QTextEdit):
                val = widget.toPlainText().strip()
                if spec.required and not val:
                    raise ValidationError(f"{spec.label} is required.", field=spec.name)
            elif isinstance(widget, QLineEdit):
                val = widget.text().strip()
                if spec.required and not val:
                    raise ValidationError(f"{spec.label} is required.", field=spec.name)
            else:
                val = None
            result[spec.name] = val
        return result
