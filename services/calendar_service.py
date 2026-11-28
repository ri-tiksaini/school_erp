"""Academic calendar service syncing HOLIDAY events with attendance holiday guards."""

from __future__ import annotations

from core.events import EventBus
from core.exceptions import ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.attendance_repository import AttendanceRepository
from db.repositories.notice_repository import NoticeRepository
from db.transaction import transaction
from models.notice import CalendarEvent
from models.user import User
from security.input_sanitizer import sanitize_text
from services.audit_service import AuditService
from utils.validators import validate_iso_date


class CalendarService:
    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._repo = NoticeRepository()
        self._att = AttendanceRepository()
        self._audit = AuditService(db_factory, bus)

    def add_event(
        self,
        actor: User | None,
        *,
        academic_year_id: int,
        title: str,
        event_type: str = "EVENT",
        start_date: str,
        end_date: str | None = None,
        description: str = "",
    ) -> int:
        require(actor, Perm.NOTICE_MANAGE)
        assert actor is not None
        clean_title = sanitize_text(title, max_length=140)
        s_date = validate_iso_date(start_date, field="start_date", required=True)
        e_date = validate_iso_date(end_date or start_date, field="end_date", required=True)
        assert s_date is not None and e_date is not None
        if not clean_title or e_date < s_date:
            raise ValidationError("Valid title and date range are required.")

        etype = event_type.upper()
        with transaction(self._db_factory, self._bus) as tx:
            eid = self._repo.insert_event(
                tx.conn,
                academic_year_id=academic_year_id,
                title=clean_title,
                event_type=etype,
                start_date=s_date,
                end_date=e_date,
                description=sanitize_text(description, max_length=500),
                user_id=actor.id,
            )
            if etype == "HOLIDAY":
                self._att.add_holiday(tx.conn, holiday_date=s_date, title=clean_title)
            self._audit.record_in_tx(
                tx,
                user_id=actor.id,
                action="CALENDAR_EVENT_ADDED",
                entity_type="calendar_event",
                entity_id=str(eid),
                after={"title": clean_title, "type": etype, "start_date": s_date},
            )
            return eid

    def list_events(self, actor: User | None, academic_year_id: int) -> list[CalendarEvent]:
        require(actor, Perm.DASHBOARD_VIEW)
        conn = self._db_factory.open()
        try:
            return self._repo.list_events(conn, academic_year_id)
        finally:
            conn.close()
    def delete_event(self, actor: User | None, event_id: int) -> None:
        require(actor, Perm.NOTICE_MANAGE)
        with transaction(self._db_factory, self._bus) as tx:
            if not self._repo.delete_event(tx.conn, event_id):
                raise ValidationError("Calendar event not found.")
            self._audit.record_in_tx(
                tx,
                user_id=actor.id if actor else None,
                action="CALENDAR_EVENT_DELETED",
                entity_type="calendar_event",
                entity_id=str(event_id),
            )
