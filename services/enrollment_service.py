"""Student enrollment, bulk enrollment, mid-year section transfer, and TC withdrawal service."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import date

from core.events import EventBus
from core.exceptions import ConflictError, NotFoundError, PermissionDenied, ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.base_repository import utc_now_iso
from db.repositories.enrollment_repository import EnrollmentRepository
from db.repositories.student_repository import StudentRepository
from db.transaction import transaction
from models.enrollment import Enrollment, EnrollmentRow
from models.user import User
from security.input_sanitizer import sanitize_text
from services.audit_service import AuditService
from utils.validators import validate_iso_date


class EnrollmentService:
    """Manages student placements while preserving complete historical transfer trails."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._enrollments = EnrollmentRepository()
        self._students = StudentRepository()
        self._audit = AuditService(db_factory, bus)

    def _guard_manage(self, actor: User | None, entity_id: str = "*") -> User:
        try:
            require(actor, Perm.ENROLLMENT_MANAGE)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor,
                permission=Perm.ENROLLMENT_MANAGE,
                entity_type="enrollment",
                entity_id=entity_id,
            )
            raise
        assert actor is not None
        return actor

    def enroll(
        self,
        actor: User | None,
        *,
        student_id: int,
        academic_year_id: int,
        section_id: int,
        roll_no: int | None = None,
        enrolled_on: str | None = None,
    ) -> Enrollment:
        """Enroll a student into a section for an academic year."""
        authed = self._guard_manage(actor, entity_id=str(student_id))
        enr_date = (
            validate_iso_date(enrolled_on, field="enrolled_on", required=True)
            if enrolled_on
            else date.today().isoformat()
        )
        assert enr_date is not None

        with transaction(self._db_factory, self._bus) as tx:
            if self._students.get_by_id(tx.conn, student_id) is None:
                raise NotFoundError(f"Student {student_id} not found.")
            existing = self._enrollments.get_active(
                tx.conn, student_id=student_id, academic_year_id=academic_year_id
            )
            if existing is not None:
                raise ConflictError(
                    f"Student is already actively enrolled in {existing.section_label} for this year. "
                    "Use transfer_section() to move them mid-year."
                )

            assigned_roll = roll_no or self._enrollments.next_roll_no(
                tx.conn, academic_year_id=academic_year_id, section_id=section_id
            )
            enr_id = self._enrollments.insert(
                tx.conn,
                student_id=student_id,
                academic_year_id=academic_year_id,
                section_id=section_id,
                roll_no=assigned_roll,
                enrolled_on=enr_date,
            )
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="STUDENT_ENROLLED",
                entity_type="enrollment",
                entity_id=str(enr_id),
                after={
                    "student_id": student_id,
                    "academic_year_id": academic_year_id,
                    "section_id": section_id,
                    "roll_no": assigned_roll,
                },
            )
            tx.after_commit("enrollment.changed", student_id=student_id, section_id=section_id)
            created = self._enrollments.get_active(
                tx.conn, student_id=student_id, academic_year_id=academic_year_id
            )

        assert created is not None
        return created

    def bulk_enroll(
        self,
        actor: User | None,
        *,
        academic_year_id: int,
        assignments: Sequence[tuple[int, int]],
        enrolled_on: str | None = None,
    ) -> int:
        """Enroll thousands of (student_id, section_id) pairs in one atomic transaction."""
        authed = self._guard_manage(actor, entity_id="bulk")
        if not assignments:
            return 0
        enr_date = (
            validate_iso_date(enrolled_on, field="enrolled_on", required=True)
            if enrolled_on
            else date.today().isoformat()
        )
        assert enr_date is not None
        now = utc_now_iso()

        with transaction(self._db_factory, self._bus) as tx:
            next_rolls: dict[int, int] = defaultdict(int)
            rows_to_insert: list[tuple[object, ...]] = []
            for student_id, section_id in assignments:
                if next_rolls[section_id] == 0:
                    next_rolls[section_id] = self._enrollments.next_roll_no(
                        tx.conn, academic_year_id=academic_year_id, section_id=section_id
                    )
                roll = next_rolls[section_id]
                next_rolls[section_id] += 1
                rows_to_insert.append(
                    (student_id, academic_year_id, section_id, roll, enr_date, now, now)
                )

            count = self._enrollments.bulk_insert(tx.conn, rows_to_insert)
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="STUDENTS_BULK_ENROLLED",
                entity_type="enrollment",
                entity_id="bulk",
                after={"academic_year_id": academic_year_id, "count": count},
            )
            return count

    def transfer_section(
        self,
        actor: User | None,
        *,
        student_id: int,
        academic_year_id: int,
        new_section_id: int,
        effective_date: str,
        reason: str,
    ) -> Enrollment:
        """Transfer a student mid-year without losing prior enrollment, attendance, or marks history."""
        authed = self._guard_manage(actor, entity_id=str(student_id))
        eff_date = validate_iso_date(effective_date, field="effective_date", required=True)
        assert eff_date is not None
        clean_reason = sanitize_text(reason, max_length=250)
        if len(clean_reason) < 3:
            raise ValidationError("Transfer reason is required.", field="reason")

        with transaction(self._db_factory, self._bus) as tx:
            current = self._enrollments.get_active(
                tx.conn, student_id=student_id, academic_year_id=academic_year_id
            )
            if current is None:
                raise NotFoundError("No active enrollment found for this student in the selected year.")
            if current.section_id == new_section_id:
                raise ConflictError("Student is already in the target section.")

            self._enrollments.close_enrollment(
                tx.conn,
                current.id,
                new_status="TRANSFERRED",
                ended_on=eff_date,
                reason=clean_reason,
            )
            new_roll = self._enrollments.next_roll_no(
                tx.conn, academic_year_id=academic_year_id, section_id=new_section_id
            )
            new_id = self._enrollments.insert(
                tx.conn,
                student_id=student_id,
                academic_year_id=academic_year_id,
                section_id=new_section_id,
                roll_no=new_roll,
                enrolled_on=eff_date,
            )
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="SECTION_TRANSFERRED",
                entity_type="enrollment",
                entity_id=str(new_id),
                before={"section_id": current.section_id, "enrollment_id": current.id},
                after={"section_id": new_section_id, "enrollment_id": new_id, "roll_no": new_roll},
                reason=clean_reason,
            )
            tx.after_commit("enrollment.changed", student_id=student_id, section_id=new_section_id)
            updated = self._enrollments.get_active(
                tx.conn, student_id=student_id, academic_year_id=academic_year_id
            )

        assert updated is not None
        return updated

    def withdraw_tc(
        self,
        actor: User | None,
        *,
        student_id: int,
        academic_year_id: int,
        exit_date: str,
        reason: str,
    ) -> None:
        """Withdraw a student with Transfer Certificate, closing active enrollment cleanly."""
        authed = self._guard_manage(actor, entity_id=str(student_id))
        clean_exit = validate_iso_date(exit_date, field="exit_date", required=True)
        assert clean_exit is not None
        clean_reason = sanitize_text(reason, max_length=250) or "Transfer Certificate issued"

        with transaction(self._db_factory, self._bus) as tx:
            current = self._enrollments.get_active(
                tx.conn, student_id=student_id, academic_year_id=academic_year_id
            )
            if current is not None:
                self._enrollments.close_enrollment(
                    tx.conn,
                    current.id,
                    new_status="WITHDRAWN",
                    ended_on=clean_exit,
                    reason=clean_reason,
                )
            self._students.update(tx.conn, student_id, {"status": "WITHDRAWN"})
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="STUDENT_WITHDRAWN_TC",
                entity_type="student",
                entity_id=str(student_id),
                after={"status": "WITHDRAWN", "exit_date": clean_exit},
                reason=clean_reason,
            )
            tx.after_commit("student.updated", student_id=student_id)

    def history_for_student(self, actor: User | None, student_id: int) -> list[Enrollment]:
        """Return full enrollment history (active + transferred + completed) for a student."""
        require(actor, Perm.STUDENT_VIEW)
        conn = self._db_factory.open()
        try:
            return self._enrollments.history_for_student(conn, student_id)
        finally:
            conn.close()

    def roster_for_section(
        self, actor: User | None, *, academic_year_id: int, section_id: int
    ) -> list[EnrollmentRow]:
        """Return active students enrolled in a section."""
        require(actor, Perm.STUDENT_VIEW)
        conn = self._db_factory.open()
        try:
            return self._enrollments.roster_for_section(
                conn, academic_year_id=academic_year_id, section_id=section_id
            )
        finally:
            conn.close()
