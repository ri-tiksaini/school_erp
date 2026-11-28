"""Admin screen for creating users, toggling active status, and unlocking accounts."""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.context import AppContext
from core.permissions import Perm
from models.enums import RoleCode
from models.user import Role, User, UserCreate
from services.auth_service import AuthService
from services.user_service import UserService
from ui.views.base_view import BaseView
from ui.widgets.confirm_dialog import confirm_action
from ui.widgets.message_bar import MessageBar


class _CreateUserDialog(QDialog):
    """Modal dialog collecting validated inputs for a new user account."""

    def __init__(self, roles: list[Role], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Create User")
        self.setMinimumWidth(380)

        layout = QVBoxLayout(self)
        self.message_bar = MessageBar(self)
        layout.addWidget(self.message_bar)

        form = QFormLayout()
        self.username_input = QLineEdit(self)
        self.full_name_input = QLineEdit(self)
        self.role_combo = QComboBox(self)
        for role in roles:
            self.role_combo.addItem(f"{role.name} ({role.code.value})", role.code)
        self.password_input = QLineEdit(self)
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.must_change_checkbox = QCheckBox("Require password change on next login", self)
        self.must_change_checkbox.setChecked(True)

        form.addRow("Username:", self.username_input)
        form.addRow("Full Name:", self.full_name_input)
        form.addRow("Role:", self.role_combo)
        form.addRow("Initial Password:", self.password_input)
        form.addRow("", self.must_change_checkbox)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel_btn = QPushButton("Cancel", self)
        cancel_btn.setProperty("secondary", True)
        save_btn = QPushButton("Create User", self)
        cancel_btn.clicked.connect(self.reject)
        save_btn.clicked.connect(self.accept)
        buttons.addWidget(cancel_btn)
        buttons.addWidget(save_btn)
        layout.addLayout(buttons)

    def to_payload(self) -> UserCreate:
        """Convert dialog inputs into a UserCreate DTO."""
        role_code: RoleCode = self.role_combo.currentData()
        return UserCreate(
            username=self.username_input.text(),
            full_name=self.full_name_input.text(),
            password=self.password_input.text(),
            role_code=role_code,
            must_change_password=self.must_change_checkbox.isChecked(),
        )


class UserManagementView(BaseView):
    """Administrator view for managing School ERP user accounts."""

    view_title = "User Management"
    breadcrumb = "Administration / Users"
    required_perm = Perm.USER_MANAGE

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._user_service = UserService(ctx.db_factory, ctx.bus)
        self._auth_service = AuthService(ctx.db_factory, ctx.bus)
        self._users: list[User] = []

        self._new_btn = QPushButton("+ New User", self)
        self._toggle_btn = QPushButton("Toggle Active", self)
        self._toggle_btn.setProperty("secondary", True)
        self._unlock_btn = QPushButton("Unlock", self)
        self._unlock_btn.setProperty("secondary", True)
        self._reset_btn = QPushButton("Force Password Reset", self)
        self._reset_btn.setProperty("secondary", True)
        self._delete_btn = QPushButton("Delete User", self)
        self._delete_btn.setProperty("danger", True)
        self._refresh_btn = QPushButton("Refresh", self)
        self._refresh_btn.setProperty("secondary", True)

        self._new_btn.clicked.connect(self._on_create_user)
        self._toggle_btn.clicked.connect(self._on_toggle_active)
        self._unlock_btn.clicked.connect(self._on_unlock)
        self._reset_btn.clicked.connect(self._on_force_reset)
        self._delete_btn.clicked.connect(self._on_delete_user)
        self._refresh_btn.clicked.connect(self.refresh)

        for btn in (
            self._new_btn,
            self._toggle_btn,
            self._unlock_btn,
            self._reset_btn,
            self._delete_btn,
            self._refresh_btn,
        ):
            self.toolbar_layout.addWidget(btn)

        self._table = QTableWidget(0, 6, self)
        self._table.setHorizontalHeaderLabels(
            ["Username", "Full Name", "Role", "Status", "Locked Until", "Last Login (UTC)"]
        )
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.content_layout.addWidget(self._table)

    def _actor(self) -> User | None:
        return self.ctx.session.current_user() if self.ctx.session else None

    def _selected_user(self) -> User | None:
        row = self._table.currentRow()
        if row < 0 or row >= len(self._users):
            self.message_bar.show_info("Select a user row first.")
            return None
        return self._users[row]

    def refresh(self) -> None:
        """Fetch all users through UserService and populate the table."""
        users = self.run_service(self._user_service.list_users, self._actor())
        if users is None:
            return
        self._users = users
        self._table.setRowCount(len(users))
        for row_idx, user in enumerate(users):
            values = (
                user.username,
                user.full_name,
                f"{user.role_name} ({user.role_code.value})",
                "Active" if user.is_active else "Inactive",
                user.locked_until or "—",
                user.last_login_at or "Never",
            )
            for col_idx, text in enumerate(values):
                self._table.setItem(row_idx, col_idx, QTableWidgetItem(text))

    def _on_create_user(self) -> None:
        roles = self.run_service(self._user_service.list_roles, self._actor())
        if not roles:
            return
        dialog = _CreateUserDialog(roles, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        created = self.run_service(
            self._user_service.create_user, self._actor(), dialog.to_payload()
        )
        if created is not None:
            self.message_bar.show_success(
                f"Created user '{created.username}' with role {created.role_name}."
            )
            self.refresh()

    def _on_toggle_active(self) -> None:
        target = self._selected_user()
        if target is None:
            return
        updated = self.run_service(
            self._user_service.set_active, self._actor(), target.id, not target.is_active
        )
        if updated is not None:
            state = "activated" if updated.is_active else "deactivated"
            self.message_bar.show_success(f"User '{updated.username}' {state}.")
            self.refresh()

    def _on_unlock(self) -> None:
        target = self._selected_user()
        if target is None:
            return
        res = self.run_service(self._auth_service.unlock_account, self._actor(), target.id)
        if res is None and self.message_bar.isVisible():
            return
        self.message_bar.show_success(f"Unlocked account '{target.username}'.")
        self.refresh()

    def _on_force_reset(self) -> None:
        target = self._selected_user()
        if target is None:
            return
        res = self.run_service(self._auth_service.force_reset, self._actor(), target.id)
        if res is None and self.message_bar.isVisible():
            return
        self.message_bar.show_success(
            f"User '{target.username}' will be prompted to change password on next login."
        )
        self.refresh()

    def _on_delete_user(self) -> None:
        target = self._selected_user()
        if target is None:
            self.message_bar.show_info("Select a user row first.")
            return
        if not confirm_action(
            self,
            title="Delete User",
            message=f"Permanently delete user '{target.username}' ({target.full_name})?",
            confirm_label="Delete",
        ):
            return
        self.run_service(self._user_service.delete_user, self._actor(), target.id)
        if not self.message_bar.isVisible():
            self.message_bar.show_success(f"Deleted user '{target.username}'.")
            self.refresh()
