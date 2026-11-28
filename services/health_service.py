"""AES-256-GCM encrypted student health and incident log service."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from core.events import EventBus
from core.exceptions import ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.notice_repository import NoticeRepository
from db.transaction import transaction
from models.enums import RoleCode
from models.notice import HealthRecord
from models.user import User
from security.encryption import decrypt_field, encrypt_field
from security.field_masking import mask_sensitive
from security.input_sanitizer import sanitize_text
from security.key_manager import KeyManager
from services.audit_service import AuditService
from utils.validators import validate_iso_date

_HEALTH_ROLES = {RoleCode.ADMIN, RoleCode.PRINCIPAL}


class HealthService:
    """Stores student medical & incident notes encrypted-at-rest and masks them by role."""

    def __init__(
        self,
        db_factory: ConnectionFactory,
        *,
        bus: EventBus | None = None,
        key_manager: KeyManager | None = None,
    ) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._key_manager = key_manager or KeyManager()
        self._repo = NoticeRepository()
        self._audit = AuditService(db_factory, bus)

    def add_record(
        self,
        actor: User | None,
        *,
        student_id: int,
        record_type: str,
        summary: str,
        record_date: str | None = None,
    ) -> int:
        require(actor, Perm.STUDENT_EDIT)
        assert actor is not None
        clean_summary = sanitize_text(summary, max_length=1000)
        if not clean_summary:
            raise ValidationError("Health record summary is required.")
        rec_date = (
            validate_iso_date(record_date, field="record_date", required=True)
            if record_date
            else date.today().isoformat()
        )
        assert rec_date is not None
        key = self._key_manager.get_master_key()
        encrypted = encrypt_field(clean_summary, key)
        assert encrypted is not None

        with transaction(self._db_factory, self._bus) as tx:
            rid = self._repo.insert_health_record(
                tx.conn,
                student_id=student_id,
                record_date=rec_date,
                record_type=record_type.upper(),
                summary_encrypted=encrypted,
                user_id=actor.id,
            )
            self._audit.record_in_tx(
                tx,
                user_id=actor.id,
                action="HEALTH_RECORD_ADDED",
                entity_type="health_record",
                entity_id=str(rid),
                after={"student_id": student_id, "record_type": record_type.upper()},
            )
            return rid

    def list_for_student(self, actor: User | None, student_id: int) -> list[HealthRecord]:
        require(actor, Perm.STUDENT_VIEW)
        key = self._key_manager.get_master_key()
        conn = self._db_factory.open()
        try:
            raw_rows = self._repo.list_health_records(conn, student_id)
        finally:
            conn.close()
        result: list[HealthRecord] = []
        for r in raw_rows:
            plain = decrypt_field(r.summary, key)
            visible = mask_sensitive(plain, actor=actor, allowed_roles=_HEALTH_ROLES)
            result.append(replace(r, summary=visible))
        return result
    def list_all(self, actor: User | None) -> list[dict[str, object]]:
        require(actor, Perm.STUDENT_VIEW)
        conn = self._db_factory.open()
        try:
            raw = self._repo.list_all_health_records(conn)
        finally:
            conn.close()
        key = self._key_manager.get_master_key()
        results: list[dict[str, object]] = []
        for row in raw:
            enc = str(row["summary_encrypted"])
            plain = decrypt_field(enc, key)
            summary = mask_sensitive(plain, actor=actor, allowed_roles=_HEALTH_ROLES)
            results.append(
                {
                    "id": int(row["id"]),
                    "student_id": int(row["student_id"]),
                    "admission_no": str(row["admission_no"]),
                    "student_name": str(row["student_name"]),
                    "record_type": str(row["record_type"]),
                    "summary": summary,
                    "recorded_at": str(row["record_date"]),
                }
            )
        return results

    def delete_record(self, actor: User | None, record_id: int) -> None:
        require(actor, Perm.STUDENT_EDIT)
        with transaction(self._db_factory, self._bus) as tx:
            if not self._repo.delete_health_record(tx.conn, record_id):
                raise ValidationError("Health record not found.")
            self._audit.record_in_tx(
                tx,
                user_id=actor.id if actor else None,
                action="HEALTH_RECORD_DELETED",
                entity_type="health_record",
                entity_id=str(record_id),
            )
