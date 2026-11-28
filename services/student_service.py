"""RBAC-enforced student lifecycle service with encrypted photos/medical notes and fast bulk import."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path
import sqlite3
import time
from typing import Any

from core.events import EventBus
from core.exceptions import ConflictError, NotFoundError, PermissionDenied, ValidationError
from core.permissions import Perm, require
from core.result import ImportReport
from db.engine import ConnectionFactory
from db.repositories.base_repository import utc_now_iso
from db.repositories.guardian_repository import GuardianRepository
from db.repositories.sequence_repository import SequenceRepository
from db.repositories.student_repository import StudentRepository
from db.transaction import transaction
from models.enums import RoleCode
from models.student import Student, StudentCreate, StudentProfile, StudentUpdate
from models.user import User
from security.encryption import decrypt_bytes, decrypt_field, encrypt_bytes, encrypt_field
from security.field_masking import mask_sensitive
from security.input_sanitizer import sanitize_text
from security.key_manager import KeyManager
from services.audit_service import AuditService
from utils.file_store import FileStore
from utils.id_generator import format_admission_no
from utils.validators import validate_email, validate_iso_date, validate_phone

_MEDICAL_ROLES = {RoleCode.ADMIN, RoleCode.PRINCIPAL}
ProgressCallback = Callable[[int, str], None]


class StudentService:
    """Manages student admissions, profile retrieval, encrypted files, and 5,000-row bulk imports."""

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
        self._students = StudentRepository()
        self._guardians = GuardianRepository()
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
                actor=actor, permission=perm, entity_type="student", entity_id=entity_id
            )
            raise
        assert actor is not None
        return actor

    def _unmask_student(self, student: Student, actor: User | None) -> Student:
        key = self._key_manager.get_master_key()
        raw_medical = decrypt_field(student.medical_notes, key)
        masked_medical = (
            mask_sensitive(raw_medical, actor=actor, allowed_roles=_MEDICAL_ROLES)
            if raw_medical
            else None
        )
        return replace(student, medical_notes=masked_medical)

    def create(self, actor: User | None, data: StudentCreate) -> Student:
        """Admit a new student with gap-free admission_no, optional encrypted photo, and audit log."""
        authed = self._guard(actor, Perm.STUDENT_CREATE)
        first_name = sanitize_text(data.first_name, max_length=80)
        last_name = sanitize_text(data.last_name, max_length=80)
        if len(first_name) < 2:
            raise ValidationError("First name must be at least 2 characters.", field="first_name")

        full_name = f"{first_name} {last_name}".strip()
        dob = validate_iso_date(data.dob, field="dob", required=False)
        admission_date = (
            validate_iso_date(data.admission_date, field="admission_date", required=True)
            if data.admission_date
            else date.today().isoformat()
        )
        assert admission_date is not None
        phone = validate_phone(data.phone, field="phone")
        email = validate_email(data.email, field="email")
        gender = sanitize_text(data.gender, max_length=20)
        blood_group = sanitize_text(data.blood_group, max_length=10)
        address = sanitize_text(data.address, max_length=300)

        key = self._key_manager.get_master_key()
        medical_enc = encrypt_field(
            sanitize_text(data.medical_notes, max_length=500) if data.medical_notes else None,
            key,
        )
        photo_rel_path: str | None = None
        if data.photo_source_path:
            photo_rel_path = self._file_store().save_file(
                Path(data.photo_source_path), category="student_photos"
            )

        adm_year = int(admission_date[:4])
        with transaction(self._db_factory, self._bus) as tx:
            if data.admission_no and data.admission_no.strip():
                adm_no = sanitize_text(data.admission_no, max_length=32)
            else:
                seq, _ = self._sequences.next_block(
                    tx.conn, seq_key="admission_no", fiscal_year=str(adm_year), count=1
                )
                adm_no = format_admission_no(adm_year, seq)

            try:
                student_id = self._students.insert(
                    tx.conn,
                    admission_no=adm_no,
                    first_name=first_name,
                    last_name=last_name,
                    full_name=full_name,
                    dob=dob,
                    gender=gender,
                    blood_group=blood_group,
                    phone=phone,
                    email=email,
                    address=address,
                    photo_rel_path=photo_rel_path,
                    admission_date=admission_date,
                    medical_notes_encrypted=medical_enc,
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError(f"Admission number '{adm_no}' already exists.") from exc

            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="STUDENT_CREATED",
                entity_type="student",
                entity_id=str(student_id),
                after={"admission_no": adm_no, "full_name": full_name},
            )
            tx.after_commit("student.created", student_id=student_id, admission_no=adm_no)
            created = self._students.get_by_id(tx.conn, student_id)

        assert created is not None
        return self._unmask_student(created, authed)

    def update(self, actor: User | None, student_id: int, data: StudentUpdate) -> Student:
        """Update student details with diff-based before/after audit logging."""
        authed = self._guard(actor, Perm.STUDENT_EDIT, entity_id=str(student_id))
        key = self._key_manager.get_master_key()

        with transaction(self._db_factory, self._bus) as tx:
            existing = self._students.get_by_id(tx.conn, student_id)
            if existing is None:
                raise NotFoundError(f"Student {student_id} not found.")

            updates: dict[str, Any] = {}
            before: dict[str, Any] = {}
            after: dict[str, Any] = {}

            new_first = (
                sanitize_text(data.first_name, max_length=80)
                if data.first_name is not None
                else existing.first_name
            )
            new_last = (
                sanitize_text(data.last_name, max_length=80)
                if data.last_name is not None
                else existing.last_name
            )
            if new_first != existing.first_name or new_last != existing.last_name:
                if len(new_first) < 2:
                    raise ValidationError("First name must be at least 2 characters.", field="first_name")
                updates["first_name"] = new_first
                updates["last_name"] = new_last
                updates["full_name"] = f"{new_first} {new_last}".strip()
                before["full_name"] = existing.full_name
                after["full_name"] = updates["full_name"]

            if data.dob is not None:
                clean_dob = validate_iso_date(data.dob, field="dob", required=False)
                if clean_dob != existing.dob:
                    updates["dob"] = clean_dob
                    before["dob"] = existing.dob
                    after["dob"] = clean_dob

            if data.phone is not None:
                clean_phone = validate_phone(data.phone, field="phone")
                if clean_phone != existing.phone:
                    updates["phone"] = clean_phone
                    before["phone"] = existing.phone
                    after["phone"] = clean_phone

            if data.email is not None:
                clean_email = validate_email(data.email, field="email")
                if clean_email != existing.email:
                    updates["email"] = clean_email
                    before["email"] = existing.email
                    after["email"] = clean_email

            for attr in ("gender", "blood_group", "address"):
                val = getattr(data, attr)
                if val is not None:
                    clean_val = sanitize_text(val, max_length=300)
                    if clean_val != getattr(existing, attr):
                        updates[attr] = clean_val
                        before[attr] = getattr(existing, attr)
                        after[attr] = clean_val

            if data.medical_notes is not None:
                updates["medical_notes_encrypted"] = encrypt_field(
                    sanitize_text(data.medical_notes, max_length=500), key
                )
                after["medical_notes"] = "[UPDATED]"

            if data.photo_source_path:
                updates["photo_rel_path"] = self._file_store().save_file(
                    Path(data.photo_source_path), category="student_photos"
                )
                after["photo"] = "[UPDATED]"

            if updates:
                self._students.update(tx.conn, student_id, updates)
                self._audit.record_in_tx(
                    tx,
                    user_id=authed.id,
                    action="STUDENT_UPDATED",
                    entity_type="student",
                    entity_id=str(student_id),
                    before=before,
                    after=after,
                )
                tx.after_commit("student.updated", student_id=student_id)

            updated = self._students.get_by_id(tx.conn, student_id)

        assert updated is not None
        return self._unmask_student(updated, authed)

    def get(self, actor: User | None, student_id: int) -> StudentProfile:
        """Fetch student profile, guardians, and siblings in a single fast call (<200 ms)."""
        authed = self._guard(actor, Perm.STUDENT_VIEW, entity_id=str(student_id))
        conn = self._db_factory.open()
        try:
            student = self._students.get_by_id(conn, student_id)
            if student is None:
                raise NotFoundError(f"Student {student_id} not found.")
            guardians = tuple(self._guardians.list_for_student(conn, student_id))
            siblings = tuple(self._students.siblings_of(conn, student_id))
        finally:
            conn.close()

        return StudentProfile(
            student=self._unmask_student(student, authed),
            guardians=guardians,
            siblings=siblings,
        )

    def read_photo_bytes(self, actor: User | None, rel_path: str) -> bytes:
        """Decrypt a student's stored photo in memory for QPixmap rendering."""
        self._guard(actor, Perm.STUDENT_VIEW)
        return self._file_store().read_bytes(rel_path)

    def list_students(self, actor: User | None, *, include_inactive: bool = False) -> list[Student]:
        """List students for StudentListView."""
        self._guard(actor, Perm.STUDENT_VIEW)
        conn = self._db_factory.open()
        try:
            return self._students.list_all(conn, include_inactive=include_inactive)
        finally:
            conn.close()

    def deactivate(self, actor: User | None, student_id: int, reason: str) -> None:
        """Soft-deactivate a student with a mandatory audited reason (never hard-delete)."""
        authed = self._guard(actor, Perm.STUDENT_DEACTIVATE, entity_id=str(student_id))
        clean_reason = sanitize_text(reason, max_length=250)
        if len(clean_reason) < 3:
            raise ValidationError("A brief deactivation reason is required.", field="reason")

        with transaction(self._db_factory, self._bus) as tx:
            existing = self._students.get_by_id(tx.conn, student_id)
            if existing is None:
                raise NotFoundError(f"Student {student_id} not found.")
            self._students.deactivate(tx.conn, student_id)
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="STUDENT_DEACTIVATED",
                entity_type="student",
                entity_id=str(student_id),
                before={"status": existing.status},
                after={"status": "INACTIVE"},
                reason=clean_reason,
            )
            tx.after_commit("student.deactivated", student_id=student_id)

    def bulk_create(
        self,
        actor: User | None,
        rows: Sequence[dict[str, str]],
        *,
        on_progress: ProgressCallback | None = None,
    ) -> ImportReport:
        """Validate and bulk-insert thousands of students in one atomic transaction (<60 s for 5,000)."""
        authed = self._guard(actor, Perm.DATA_IMPORT)
        t0 = time.perf_counter()
        total = len(rows)
        if total == 0:
            return ImportReport(0, 0, 0, (), 0.0)

        if on_progress:
            on_progress(5, f"Validating {total:,} student rows...")

        today_iso = date.today().isoformat()
        adm_year = date.today().year
        now = utc_now_iso()
        valid_records: list[dict[str, Any]] = []
        errors: list[str] = []

        for idx, raw in enumerate(rows, start=2):
            first = sanitize_text(raw.get("first_name", ""), max_length=80)
            last = sanitize_text(raw.get("last_name", ""), max_length=80)
            if not first and raw.get("full_name"):
                parts = sanitize_text(raw["full_name"], max_length=160).split(" ", 1)
                first = parts[0]
                last = parts[1] if len(parts) > 1 else ""
            if len(first) < 2:
                errors.append(f"Row {idx}: missing or invalid first_name.")
                continue

            try:
                dob = validate_iso_date(raw.get("dob"), field="dob", required=False)
                adm_date = (
                    validate_iso_date(raw.get("admission_date"), field="admission_date", required=False)
                    or today_iso
                )
                phone = validate_phone(raw.get("phone"), field="phone")
                email = validate_email(raw.get("email"), field="email")
            except ValidationError as exc:
                errors.append(f"Row {idx}: {exc.message}")
                continue

            valid_records.append(
                {
                    "admission_no": sanitize_text(raw.get("admission_no", ""), max_length=32) or None,
                    "first_name": first,
                    "last_name": last,
                    "full_name": f"{first} {last}".strip(),
                    "dob": dob,
                    "gender": sanitize_text(raw.get("gender", ""), max_length=20),
                    "blood_group": sanitize_text(raw.get("blood_group", ""), max_length=10),
                    "phone": phone,
                    "email": email,
                    "address": sanitize_text(raw.get("address", ""), max_length=300),
                    "admission_date": adm_date,
                }
            )
            if on_progress and (idx % max(1, total // 10) == 0):
                pct = 5 + int(((idx - 1) / total) * 45)
                on_progress(pct, f"Validated {idx - 1:,} / {total:,} rows...")

        created_count = 0
        if valid_records:
            auto_count = sum(1 for r in valid_records if not r["admission_no"])
            with transaction(self._db_factory, self._bus) as tx:
                next_seq = 0
                if auto_count > 0:
                    start_seq, _ = self._sequences.next_block(
                        tx.conn, seq_key="admission_no", fiscal_year=str(adm_year), count=auto_count
                    )
                    next_seq = start_seq

                batch_tuples: list[tuple[Any, ...]] = []
                for rec in valid_records:
                    adm_no = rec["admission_no"]
                    if not adm_no:
                        adm_no = format_admission_no(adm_year, next_seq)
                        next_seq += 1
                    batch_tuples.append(
                        (
                            adm_no,
                            rec["first_name"],
                            rec["last_name"],
                            rec["full_name"],
                            rec["dob"],
                            rec["gender"],
                            rec["blood_group"],
                            rec["phone"],
                            rec["email"],
                            rec["address"],
                            None,
                            rec["admission_date"],
                            None,
                            now,
                            now,
                        )
                    )

                if on_progress:
                    on_progress(60, f"Inserting {len(batch_tuples):,} students into SQLite...")

                chunk_size = 1000
                for offset in range(0, len(batch_tuples), chunk_size):
                    chunk = batch_tuples[offset : offset + chunk_size]
                    created_count += self._students.bulk_insert(tx.conn, chunk)
                    if on_progress:
                        pct = 60 + int(((offset + len(chunk)) / len(batch_tuples)) * 35)
                        on_progress(pct, f"Inserted {offset + len(chunk):,} / {len(batch_tuples):,}...")

                self._audit.record_in_tx(
                    tx,
                    user_id=authed.id,
                    action="STUDENTS_BULK_IMPORTED",
                    entity_type="student",
                    entity_id="bulk",
                    after={"created_count": created_count, "failed_count": len(errors)},
                )
                tx.after_commit("student.bulk_imported", count=created_count)

        elapsed = time.perf_counter() - t0
        if on_progress:
            on_progress(100, f"Imported {created_count:,} students in {elapsed:.2f}s.")
        return ImportReport(
            total_rows=total,
            created_count=created_count,
            failed_count=len(errors),
            errors=tuple(errors[:50]),
            elapsed_seconds=elapsed,
        )
    def delete(self, actor: User | None, student_id: int) -> None:
        require(actor, Perm.STUDENT_EDIT)
        try:
            with transaction(self._db_factory, self._bus) as tx:
                if not self._students.delete_hard(tx.conn, student_id):
                    raise NotFoundError(f"Student {student_id} not found.")
                self._audit.record_in_tx(
                    tx,
                    user_id=actor.id if actor else None,
                    action="STUDENT_DELETED",
                    entity_type="student",
                    entity_id=str(student_id),
                )
                tx.after_commit("student.deleted", student_id=student_id)
        except sqlite3.IntegrityError as exc:
            raise ValidationError(
                "Cannot permanently delete a student with fee, attendance, exam, or enrollment records. Use Deactivate instead."
            ) from exc
