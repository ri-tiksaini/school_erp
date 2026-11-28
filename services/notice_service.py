"""Notice board publishing, user acknowledgements, and offline message outbox service."""

from __future__ import annotations

from core.events import EventBus
from core.exceptions import ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.notice_repository import NoticeRepository
from db.transaction import transaction
from models.notice import Notice, OutboxMessage
from models.user import User
from security.input_sanitizer import sanitize_text
from services.audit_service import AuditService
from utils.validators import validate_iso_date


class NoticeService:
    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._repo = NoticeRepository()
        self._audit = AuditService(db_factory, bus)

    def publish(
        self,
        actor: User | None,
        *,
        title: str,
        body: str,
        audience: str = "ALL",
        expires_on: str | None = None,
    ) -> int:
        require(actor, Perm.NOTICE_MANAGE)
        assert actor is not None
        clean_title = sanitize_text(title, max_length=160)
        clean_body = sanitize_text(body, max_length=4000)
        if not clean_title or not clean_body:
            raise ValidationError("Notice title and body are required.")
        exp = validate_iso_date(expires_on, field="expires_on", required=False)
        with transaction(self._db_factory, self._bus) as tx:
            nid = self._repo.insert_notice(
                tx.conn,
                title=clean_title,
                body=clean_body,
                audience=audience.upper(),
                user_id=actor.id,
                expires_on=exp,
            )
            self._audit.record_in_tx(
                tx,
                user_id=actor.id,
                action="NOTICE_PUBLISHED",
                entity_type="notice",
                entity_id=str(nid),
                after={"title": clean_title, "audience": audience.upper()},
            )
            return nid

    def acknowledge(self, actor: User | None, notice_id: int) -> None:
        require(actor, Perm.DASHBOARD_VIEW)
        assert actor is not None
        with transaction(self._db_factory, self._bus) as tx:
            self._repo.acknowledge(tx.conn, notice_id=notice_id, user_id=actor.id)

    def list_notices(self, actor: User | None) -> list[Notice]:
        require(actor, Perm.DASHBOARD_VIEW)
        conn = self._db_factory.open()
        try:
            return self._repo.list_notices(conn)
        finally:
            conn.close()

    def queue_message(
        self,
        actor: User | None,
        *,
        recipient: str,
        body: str,
        channel: str = "SMS",
        subject: str = "",
    ) -> int:
        """Queue an offline message to the 'send later' outbox without requiring internet."""
        require(actor, Perm.NOTICE_MANAGE)
        assert actor is not None
        clean_rec = sanitize_text(recipient, max_length=120)
        clean_body = sanitize_text(body, max_length=2000)
        if not clean_rec or not clean_body:
            raise ValidationError("Recipient and message body are required.")
        with transaction(self._db_factory, self._bus) as tx:
            mid = self._repo.insert_outbox(
                tx.conn,
                recipient=clean_rec,
                channel=channel.upper(),
                subject=sanitize_text(subject, max_length=160),
                body=clean_body,
                user_id=actor.id,
            )
            self._audit.record_in_tx(
                tx,
                user_id=actor.id,
                action="OUTBOX_MESSAGE_QUEUED",
                entity_type="message_outbox",
                entity_id=str(mid),
                after={"channel": channel.upper(), "recipient": clean_rec},
            )
            return mid

    def list_outbox(self, actor: User | None) -> list[OutboxMessage]:
        require(actor, Perm.NOTICE_MANAGE)
        conn = self._db_factory.open()
        try:
            return self._repo.list_outbox(conn)
        finally:
            conn.close()
    def delete_notice(self, actor: User | None, notice_id: int) -> None:
        require(actor, Perm.NOTICE_MANAGE)
        with transaction(self._db_factory, self._bus) as tx:
            if not self._repo.delete_notice(tx.conn, notice_id):
                raise ValidationError("Notice not found.")
            self._audit.record_in_tx(
                tx,
                user_id=actor.id if actor else None,
                action="NOTICE_DELETED",
                entity_type="notice",
                entity_id=str(notice_id),
            )
