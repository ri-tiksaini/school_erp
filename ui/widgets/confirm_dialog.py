"""Standard confirmation dialog for destructive or irreversible user actions."""

from __future__ import annotations

from PyQt6.QtWidgets import QMessageBox, QWidget


def confirm_action(
    parent: QWidget | None,
    *,
    title: str,
    message: str,
    confirm_label: str = "Confirm",
    cancel_label: str = "Cancel",
) -> bool:
    """Prompt the user with a modal Yes/No confirmation and return True only if confirmed."""
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(message)
    box.setIcon(QMessageBox.Icon.Question)
    confirm_btn = box.addButton(confirm_label, QMessageBox.ButtonRole.AcceptRole)
    box.addButton(cancel_label, QMessageBox.ButtonRole.RejectRole)
    box.exec()
    return box.clickedButton() == confirm_btn
