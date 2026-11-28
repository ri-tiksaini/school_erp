"""Guardian management and automatic sibling linking via shared guardians."""

from __future__ import annotations

from core.events import EventBus
from core.exceptions import NotFoundError, PermissionDenied, ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.guardian_repository import GuardianRepository
from db.repositories.student_repository import StudentRepository
from db.transaction import transaction
from models.guardian import Guardian, GuardianCreate
from models.user import User
from security.input_sanitizer import sanitize_text
from services.audit_service import AuditService
from utils.validators import validate_email, validate_phone


class GuardianService:
    """Creates guardians and links them to students (reusing existing guardian by phone when matched)."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._guardians = GuardianRepository()
        self._students = StudentRepository()
        self._audit = AuditService(db_factory, bus)

    def add_guardian(self, actor: User | None, student_id: int, data: GuardianCreate) -> Guardian:
        """Create or reuse a guardian and link them to the target student."""
        try:
            require(actor, Perm.STUDENT_EDIT)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor,
                permission=Perm.STUDENT_EDIT,
                entity_type="guardian",
                entity_id=str(student_id),
            )
            raise
        assert actor is not None

        full_name = sanitize_text(data.full_name, max_length=120)
        if len(full_name) < 2:
            raise ValidationError("Guardian full name is required.", field="full_name")
        phone = validate_phone(data.phone, field="phone")
        email = validate_email(data.email, field="email")
        occupation = sanitize_text(data.occupation, max_length=100)
        address = sanitize_text(data.address, max_length=300)
        relationship = sanitize_text(data.relationship, max_length=40) or "Parent"

        with transaction(self._db_factory, self._bus) as tx:
            if self._students.get_by_id(tx.conn, student_id) is None:
                raise NotFoundError(f"Student {student_id} not found.")

            existing = self._guardians.find_by_phone(tx.conn, phone) if phone else None
            if existing is not None:
                guardian_id = existing.id
            else:
                guardian_id = self._guardians.insert(
                    tx.conn,
                    full_name=full_name,
                    phone=phone,
                    email=email,
                    occupation=occupation,
                    address=address,
                )

            self._guardians.link_to_student(
                tx.conn,
                student_id=student_id,
                guardian_id=guardian_id,
                relationship=relationship,
                is_primary=data.is_primary,
            )
            self._audit.record_in_tx(
                tx,
                user_id=actor.id,
                action="GUARDIAN_LINKED",
                entity_type="student",
                entity_id=str(student_id),
                after={"guardian_id": guardian_id, "relationship": relationship},
            )
            tx.after_commit("student.updated", student_id=student_id)
            linked = [g for g in self._guardians.list_for_student(tx.conn, student_id) if g.id == guardian_id]

        return linked[0]
