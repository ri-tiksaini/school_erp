"""RBAC-enforced staff directory service with AES-256-GCM encrypted bank details and photos."""

from __future__ import annotations

import sqlite3

from dataclasses import replace
from datetime import date
from pathlib import Path

from core.events import EventBus
from core.exceptions import NotFoundError, PermissionDenied, ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.sequence_repository import SequenceRepository
from db.repositories.staff_repository import StaffRepository
from db.transaction import transaction
from models.enums import RoleCode
from models.staff import Staff, StaffCreate
from models.user import User
from security.encryption import decrypt_bytes, decrypt_field, encrypt_bytes, encrypt_field
from security.field_masking import mask_sensitive
from security.input_sanitizer import sanitize_text
from security.key_manager import KeyManager
from services.audit_service import AuditService
from utils.file_store import FileStore
from utils.id_generator import format_employee_code
from utils.validators import validate_email, validate_iso_date, validate_phone

_BANK_ROLES = {RoleCode.ADMIN, RoleCode.ACCOUNTANT}


class StaffService:
    """Manages staff onboarding, directory views, encrypted bank details, and deactivation."""

    def __init__(
        self,
        db_factory: ConnectionFactory,
        *,
        files_dir: Path,
        bus: EventBus | None = None,
        key_manager: KeyManager | None = None,
    ) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._key_manager = key_manager or KeyManager()
        self._staff = StaffRepository()
        self._sequences = SequenceRepository()
        self._audit = AuditService(db_factory, bus)
        self._files_dir = Path(files_dir)

    def _file_store(self) -> FileStore:
        key = self._key_manager.get_master_key()
        return FileStore(
            self._files_dir,
            encrypt_fn=lambda data: encrypt_bytes(data, key),
            decrypt_fn=lambda blob: decrypt_bytes(blob, key),
        )

    def _guard(self, actor: User | None, perm: str, entity_id: str = "*") -> User:
        try:
            require(actor, perm)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor, permission=perm, entity_type="staff", entity_id=entity_id
            )
            raise
        assert actor is not None
        return actor

    def _unmask_staff(self, staff: Staff, actor: User | None) -> Staff:
        key = self._key_manager.get_master_key()
        raw_bank = decrypt_field(staff.bank_details, key)
        masked_bank = (
            mask_sensitive(raw_bank, actor=actor, allowed_roles=_BANK_ROLES) if raw_bank else None
        )
        return replace(staff, bank_details=masked_bank)

    def create(self, actor: User | None, data: StaffCreate) -> Staff:
        """Create a staff record with gap-free employee_code and encrypted bank details."""
        authed = self._guard(actor, Perm.STAFF_MANAGE)
        full_name = sanitize_text(data.full_name, max_length=120)
        if len(full_name) < 2:
            raise ValidationError("Staff full name is required.", field="full_name")

        department = sanitize_text(data.department, max_length=60) or "General"
        designation = sanitize_text(data.designation, max_length=80)
        phone = validate_phone(data.phone, field="phone")
        email = validate_email(data.email, field="email")
        joining_date = (
            validate_iso_date(data.joining_date, field="joining_date", required=True)
            if data.joining_date
            else date.today().isoformat()
        )
        assert joining_date is not None

        key = self._key_manager.get_master_key()
        bank_enc = encrypt_field(
            sanitize_text(data.bank_details, max_length=250) if data.bank_details else None,
            key,
        )
        photo_rel_path: str | None = None
        if data.photo_source_path:
            photo_rel_path = self._file_store().save_file(
                Path(data.photo_source_path), category="staff_photos"
            )

        join_year = int(joining_date[:4])
        with transaction(self._db_factory, self._bus) as tx:
            seq, _ = self._sequences.next_block(
                tx.conn, seq_key="employee_code", fiscal_year=str(join_year), count=1
            )
            emp_code = format_employee_code(department, join_year, seq)
            staff_id = self._staff.insert(
                tx.conn,
                employee_code=emp_code,
                full_name=full_name,
                department=department,
                designation=designation,
                phone=phone,
                email=email,
                joining_date=joining_date,
                photo_rel_path=photo_rel_path,
                bank_details_encrypted=bank_enc,
            )
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="STAFF_CREATED",
                entity_type="staff",
                entity_id=str(staff_id),
                after={"employee_code": emp_code, "full_name": full_name, "department": department},
            )
            tx.after_commit("staff.created", staff_id=staff_id)
            created = self._staff.get_by_id(tx.conn, staff_id)

        assert created is not None
        return self._unmask_staff(created, authed)

    def get(self, actor: User | None, staff_id: int) -> Staff:
        """Fetch a single staff profile with role-appropriate bank detail masking."""
        authed = self._guard(actor, Perm.STAFF_VIEW, entity_id=str(staff_id))
        conn = self._db_factory.open()
        try:
            staff = self._staff.get_by_id(conn, staff_id)
        finally:
            conn.close()
        if staff is None:
            raise NotFoundError(f"Staff member {staff_id} not found.")
        return self._unmask_staff(staff, authed)

    def list_staff(self, actor: User | None, *, include_inactive: bool = False) -> list[Staff]:
        """List staff directory rows."""
        authed = self._guard(actor, Perm.STAFF_VIEW)
        conn = self._db_factory.open()
        try:
            rows = self._staff.list_all(conn, include_inactive=include_inactive)
        finally:
            conn.close()
        return [self._unmask_staff(s, authed) for s in rows]

    def read_photo_bytes(self, actor: User | None, rel_path: str) -> bytes:
        """Decrypt a staff member's stored photo in memory."""
        self._guard(actor, Perm.STAFF_VIEW)
        return self._file_store().read_bytes(rel_path)
    def update(
        self,
        actor: User | None,
        staff_id: int,
        *,
        full_name: str,
        designation: str,
        department: str,
        phone: str,
        email: str,
    ) -> Staff:
        require(actor, Perm.STAFF_MANAGE)
        clean_name = sanitize_text(full_name, max_length=120)
        if not clean_name:
            raise ValidationError("Staff full name is required.", field="full_name")
        with transaction(self._db_factory, self._bus) as tx:
            if not self._staff.update(
                tx.conn,
                staff_id,
                full_name=clean_name,
                designation=sanitize_text(designation, max_length=80),
                department=sanitize_text(department, max_length=80),
                phone=sanitize_text(phone, max_length=32),
                email=sanitize_text(email, max_length=120),
            ):
                raise NotFoundError(f"Staff {staff_id} not found.")
            updated = self._staff.get_by_id(tx.conn, staff_id)
            assert updated is not None
            self._audit.record_in_tx(
                tx,
                user_id=actor.id if actor else None,
                action="STAFF_UPDATED",
                entity_type="staff",
                entity_id=str(staff_id),
            )
            tx.after_commit("staff.updated", staff_id=staff_id)
            return updated

    def deactivate(self, actor: User | None, staff_id: int) -> None:
        require(actor, Perm.STAFF_MANAGE)
        with transaction(self._db_factory, self._bus) as tx:
            if self._staff.get_by_id(tx.conn, staff_id) is None:
                raise NotFoundError(f"Staff {staff_id} not found.")
            self._staff.set_active(tx.conn, staff_id, False)
            self._audit.record_in_tx(
                tx,
                user_id=actor.id if actor else None,
                action="STAFF_DEACTIVATED",
                entity_type="staff",
                entity_id=str(staff_id),
            )
            tx.after_commit("staff.updated", staff_id=staff_id)

    def delete(self, actor: User | None, staff_id: int) -> None:
        require(actor, Perm.STAFF_MANAGE)
        try:
            with transaction(self._db_factory, self._bus) as tx:
                if not self._staff.delete_hard(tx.conn, staff_id):
                    raise NotFoundError(f"Staff {staff_id} not found.")
                self._audit.record_in_tx(
                    tx,
                    user_id=actor.id if actor else None,
                    action="STAFF_DELETED",
                    entity_type="staff",
                    entity_id=str(staff_id),
                )
                tx.after_commit("staff.deleted", staff_id=staff_id)
        except sqlite3.IntegrityError as exc:
            raise ValidationError(
                "Cannot permanently delete staff with payroll, leave, or timetable history. Use Deactivate instead."
            ) from exc
