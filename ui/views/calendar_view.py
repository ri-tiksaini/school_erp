"""Academic calendar and school holidays view with Add and Delete."""

from __future__ import annotations

from datetime import date

from PyQt6.QtWidgets import QInputDialog, QPushButton, QWidget

from core.context import AppContext
from core.permissions import Perm, can
from services.academic_setup_service import AcademicSetupService
from services.calendar_service import CalendarService
from ui.views.base_view import BaseView
from ui.widgets.confirm_dialog import confirm_action
from ui.widgets.data_table import DataTable
from ui.widgets.table_model import ColumnSpec


class CalendarView(BaseView):
    view_title = "Academic Calendar"
    breadcrumb = "Communication / Calendar"
    required_perm = Perm.DASHBOARD_VIEW

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(ctx, parent)
        self._academics = AcademicSetupService(ctx.db_factory, ctx.bus)
        self._cal = CalendarService(ctx.db_factory, ctx.bus)

        if can(self._actor(), Perm.NOTICE_MANAGE):
            add_btn = QPushButton("+ Add Event / Holiday", self)
            add_btn.clicked.connect(self._on_add)
            self.toolbar_layout.addWidget(add_btn)

            del_btn = QPushButton("Delete Selected", self)
            del_btn.setProperty("danger", True)
            del_btn.clicked.connect(self._on_delete)
            self.toolbar_layout.addWidget(del_btn)

        self._table = DataTable(
            (
                ColumnSpec("start_date", "Start Date"),
                ColumnSpec("end_date", "End Date"),
                ColumnSpec("event_type", "Type", alignment="center"),
                ColumnSpec("title", "Title"),
            ),
            page_size=50,
            empty_title="No academic calendar events configured",
            parent=self,
        )
        self.content_layout.addWidget(self._table, stretch=1)

    def _actor(self):
        return self.ctx.session.current_user() if self.ctx.session else None

    def refresh(self) -> None:
        ay = self._academics.get_current_year()
        if ay is None:
            self._table.set_rows([])
            return
        events = self.run_service(self._cal.list_events, self._actor(), ay.id)
        if events is None:
            return
        self._table.set_rows(
            [
                {
                    "id": e.id,
                    "start_date": e.start_date,
                    "end_date": e.end_date,
                    "event_type": e.event_type,
                    "title": e.title,
                }
                for e in events
            ]
        )

    def _on_add(self) -> None:
        ay = self._academics.get_current_year()
        if ay is None:
            self.message_bar.show_info("Create an academic year first.")
            return
        title, ok = QInputDialog.getText(self, "Calendar Event", "Event title:")
        if not ok or not title.strip():
            return
        etype, ok2 = QInputDialog.getItem(self, "Type", "Event Type:", ["EVENT", "HOLIDAY", "EXAM", "PTM"], 0, False)
        if not ok2:
            return
        dt_str, ok3 = QInputDialog.getText(self, "Date", "Date (YYYY-MM-DD):", text=date.today().isoformat())
        if not ok3:
            return
        eid = self.run_service(
            self._cal.add_event,
            self._actor(),
            academic_year_id=ay.id,
            title=title,
            event_type=etype,
            start_date=dt_str,
        )
        if eid is not None:
            self.message_bar.show_success("Calendar event saved.")
            self.refresh()

    def _on_delete(self) -> None:
        row = self._table.selected_row()
        if not row:
            self.message_bar.show_info("Select an event to delete.")
            return
        if not confirm_action(
            self,
            title="Delete Calendar Event",
            message=f"Delete calendar event '{row['title']}' ({row['start_date']})?",
            confirm_label="Delete",
        ):
            return
        self.run_service(self._cal.delete_event, self._actor(), int(row["id"]))
        if not self.message_bar.isVisible():
            self.message_bar.show_success("Calendar event deleted.")
            self.refresh()
