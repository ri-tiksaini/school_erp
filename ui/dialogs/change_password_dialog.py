"""Modal dialog allowing the signed-in user (including admin) to change their password."""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.context import AppContext
from core.exceptions import AppError
from services.auth_service import AuthService
from ui.widgets.message_bar import MessageBar


class ChangePasswordDialog(QDialog):
    """Prompts for current password and new password, enforcing password policy via AuthService."""

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self._auth = AuthService(ctx.db_factory, ctx.bus)
        user = ctx.session.current_user() if ctx.session else None

        self.setWindowTitle("Change Password")
        self.setMinimumWidth(400)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)

        who = f"{user.full_name} ({user.username})" if user else "Current User"
        layout.addWidget(QLabel(f"Account: {who}", self))
        hint = QLabel("Minimum 10 characters, at least 1 letter and 1 number, not containing username.", self)
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #64748b; font-size: 12px;")
        layout.addWidget(hint)

        self.message_bar = MessageBar(self)
        layout.addWidget(self.message_bar)

        form = QFormLayout()
        self.current_input = QLineEdit(self)
        self.current_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.new_input = QLineEdit(self)
        self.new_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm_input = QLineEdit(self)
        self.confirm_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm_input.returnPressed.connect(self._on_submit)

        form.addRow("Current Password:", self.current_input)
        form.addRow("New Password:", self.new_input)
        form.addRow("Confirm New Password:", self.confirm_input)
        layout.addLayout(form)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        cancel_btn = QPushButton("Cancel", self)
        cancel_btn.setProperty("secondary", True)
        save_btn = QPushButton("Update Password", self)
        save_btn.setDefault(True)
        cancel_btn.clicked.connect(self.reject)
        save_btn.clicked.connect(self._on_submit)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

    def _on_submit(self) -> None:
        self.message_bar.clear_message()
        user = self.ctx.session.current_user() if self.ctx.session else None
        if user is None:
            self.message_bar.show_error("No active user session.")
            return
        new_pw = self.new_input.text()
        if new_pw != self.confirm_input.text():
            self.message_bar.show_error("New password and confirmation do not match.")
            self.confirm_input.clear()
            self.confirm_input.setFocus()
            return
        try:
            self._auth.change_password(user, self.current_input.text(), new_pw)
        except AppError as exc:
            self.message_bar.show_error(exc.message)
            return
        QMessageBox.information(self, "Password Updated", "Your password has been changed successfully.")
        self.accept()
