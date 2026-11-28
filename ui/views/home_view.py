"""Landing dashboard placeholder showing current user, role, and Phase 1 status."""

from __future__ import annotations

from PyQt6.QtWidgets import QLabel, QWidget

from core.context import AppContext
from core.permission_matrix import MATRIX
from core.permissions import Perm
from ui.views.base_view import BaseView


class HomeView(BaseView):
    """Displays authenticated user identity and granted RBAC permissions."""

    view_title = "Home"
    breadcrumb = "School ERP / Home"
    required_perm = Perm.DASHBOARD_VIEW

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._summary = QLabel("", self)
        self._summary.setWordWrap(True)
        self.content_layout.addWidget(self._summary)
        self.content_layout.addStretch(1)

    def refresh(self) -> None:
        """Render the current session user's role and permission count."""
        user = self.ctx.session.current_user() if self.ctx.session else None
        if user is None:
            self._summary.setText("Not signed in.")
            return
        perms = sorted(MATRIX.get(user.role_code, frozenset()))
        self._summary.setText(
            f"Signed in as: {user.full_name} ({user.username})\n"
            f"Role: {user.role_name} [{user.role_code.value}]\n"
            f"Granted permissions ({len(perms)}): {', '.join(perms)}"
        )
