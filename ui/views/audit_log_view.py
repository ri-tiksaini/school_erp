"""Read-only append-only audit trail viewer for administrators and principals."""

from __future__ import annotations

from PyQt6.QtWidgets import QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm
from services.audit_service import AuditService
from ui.views.base_view import BaseView
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec


class AuditLogView(BaseView):
    view_title = "Audit Log (Append-Only)"
    breadcrumb = "Administration / Audit Log"
    required_perm = Perm.AUDIT_VIEW

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._audit = AuditService(ctx.db_factory, ctx.bus)

        refresh_btn = QPushButton("Refresh", self)
        refresh_btn.setProperty("secondary", True)
        refresh_btn.clicked.connect(self.refresh)
        self.toolbar_layout.addWidget(refresh_btn)

        self._table = DataTable(
            (
                ColumnSpec("created_at", "Timestamp (UTC)"),
                ColumnSpec("action", "Action"),
                ColumnSpec("entity", "Entity"),
                ColumnSpec("user_id", "User ID", alignment="center"),
                ColumnSpec("host", "Machine / IP"),
                ColumnSpec("reason", "Reason / Details"),
            ),
            page_size=50,
            search_placeholder="Filter audit log by action, entity, or reason...",
            empty_title="No audit events recorded",
            parent=self,
        )
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        entries = self.run_service(self._audit.list_recent, self._actor(), limit=500)
        if entries is None:
            return
        self._table.set_rows(
            [
                {
                    "created_at": e.created_at,
                    "action": e.action,
                    "entity": f"{e.entity_type}:{e.entity_id}",
                    "user_id": str(e.user_id) if e.user_id is not None else "—",
                    "host": e.client_ip or f"{e.os_user}@{e.hostname}",
                    "reason": e.reason or e.after_json or "—",
                }
                for e in entries
            ]
        )
