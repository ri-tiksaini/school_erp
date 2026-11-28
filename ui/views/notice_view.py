"""Noticeboard publishing, acknowledgements, and deletion screen."""

from __future__ import annotations

from PyQt6.QtWidgets import QInputDialog, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm, can
from services.notice_service import NoticeService
from ui.views.base_view import BaseView
from ui.widgets.confirm_dialog import confirm_action
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec


class NoticeView(BaseView):
    view_title = "Notices & Outbox"
    breadcrumb = "Communication / Notices"
    required_perm = Perm.DASHBOARD_VIEW

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._svc = NoticeService(ctx.db_factory, ctx.bus)

        if can(self._actor(), Perm.NOTICE_MANAGE):
            pub_btn = QPushButton("+ Publish Notice", self)
            pub_btn.clicked.connect(self._on_publish)
            self.toolbar_layout.addWidget(pub_btn)

            del_btn = QPushButton("Delete Selected", self)
            del_btn.setProperty("danger", True)
            del_btn.clicked.connect(self._on_delete)
            self.toolbar_layout.addWidget(del_btn)

        ack_btn = QPushButton("Acknowledge Selected", self)
        ack_btn.setProperty("secondary", True)
        ack_btn.clicked.connect(self._on_ack)
        self.toolbar_layout.addWidget(ack_btn)

        self._table = DataTable(
            (
                ColumnSpec("title", "Title"),
                ColumnSpec("audience", "Audience", alignment="center"),
                ColumnSpec("created_at", "Published At"),
                ColumnSpec("body", "Message"),
            ),
            page_size=50,
            empty_title="No notices published yet",
            parent=self,
        )
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        notices = self.run_service(self._svc.list_notices, self._actor())
        if notices is None:
            return
        self._table.set_rows(
            [
                {
                    "id": n.id,
                    "title": n.title,
                    "audience": n.audience,
                    "created_at": n.created_at,
                    "body": n.body,
                }
                for n in notices
            ]
        )

    def _on_publish(self) -> None:
        title, ok = QInputDialog.getText(self, "Publish Notice", "Notice title:")
        if not ok or not title.strip():
            return
        body, ok2 = QInputDialog.getMultiLineText(self, "Publish Notice", "Notice body:")
        if not ok2 or not body.strip():
            return
        aud, ok3 = QInputDialog.getItem(self, "Audience", "Target audience:", ["ALL", "STAFF", "PARENTS", "TEACHERS"], 0, False)
        if not ok3:
            return
        created = self.run_service(self._svc.publish, self._actor(), title=title, body=body, audience=aud)
        if created is not None:
            self.message_bar.show_success(f"Notice '{title}' published.")
            self.refresh()

    def _on_ack(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select a notice to acknowledge.")
            return
        self.run_service(self._svc.acknowledge, self._actor(), int(row["id"]))
        if not self.message_bar.isVisible():
            self.message_bar.show_success("Notice acknowledged.")

    def _on_delete(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select a notice to delete.")
            return
        if not confirm_action(
            self,
            title="Delete Notice",
            message=f"Delete notice '{row['title']}'?",
            confirm_label="Delete",
        ):
            return
        self.run_service(self._svc.delete_notice, self._actor(), int(row["id"]))
        if not self.message_bar.isVisible():
            self.message_bar.show_success("Notice deleted.")
            self.refresh()
