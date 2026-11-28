"""RBAC-enforced service for academic years, classes, sections, subjects, and teacher allocations."""

from __future__ import annotations

import sqlite3

from core.events import EventBus
from core.exceptions import ConflictError, PermissionDenied, ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.class_repository import ClassRepository
from db.repositories.subject_repository import SubjectRepository
from db.transaction import transaction
from models.academic_year import AcademicYear
from models.class_section import SchoolClass, Section, TeacherAllocation
from models.subject import Subject
from models.user import User
from security.input_sanitizer import sanitize_text
from services.audit_service import AuditService
from utils.validators import validate_iso_date


class AcademicSetupService:
    """Configures academic structure (years, grades, sections, subjects, teacher allocations)."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._classes = ClassRepository()
        self._subjects = SubjectRepository()
        self._audit = AuditService(db_factory, bus)

    def _guard_setup(self, actor: User | None) -> User:
        try:
            require(actor, Perm.ACADEMIC_SETUP)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor, permission=Perm.ACADEMIC_SETUP, entity_type="academic_setup"
            )
            raise
        assert actor is not None
        return actor

    def create_academic_year(
        self,
        actor: User | None,
        *,
        name: str,
        start_date: str,
        end_date: str,
        is_current: bool = True,
    ) -> AcademicYear:
        """Create an academic year (e.g. 2026-27) and optionally mark it active."""
        authed = self._guard_setup(actor)
        clean_name = sanitize_text(name, max_length=32)
        if len(clean_name) < 4:
            raise ValidationError("Academic year name is required (e.g. 2026-27).", field="name")
        start = validate_iso_date(start_date, field="start_date", required=True)
        end = validate_iso_date(end_date, field="end_date", required=True)
        assert start is not None and end is not None
        if end <= start:
            raise ValidationError("End date must be after start date.", field="end_date")

        with transaction(self._db_factory, self._bus) as tx:
            try:
                year_id = self._classes.insert_academic_year(
                    tx.conn, name=clean_name, start_date=start, end_date=end, is_current=is_current
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError(f"Academic year '{clean_name}' already exists.") from exc

            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="ACADEMIC_YEAR_CREATED",
                entity_type="academic_year",
                entity_id=str(year_id),
                after={"name": clean_name, "is_current": is_current},
            )
            return AcademicYear(year_id, clean_name, start, end, is_current)

    def list_academic_years(self) -> list[AcademicYear]:
        """List configured academic years."""
        conn = self._db_factory.open()
        try:
            return self._classes.list_academic_years(conn)
        finally:
            conn.close()

    def get_current_year(self) -> AcademicYear | None:
        """Return the currently active academic year."""
        conn = self._db_factory.open()
        try:
            return self._classes.get_current_year(conn)
        finally:
            conn.close()

    def create_class(self, actor: User | None, *, name: str, grade_order: int) -> SchoolClass:
        """Create a grade level (e.g. Class 1, grade_order=1)."""
        authed = self._guard_setup(actor)
        clean_name = sanitize_text(name, max_length=40)
        if not clean_name:
            raise ValidationError("Class name is required.", field="name")

        with transaction(self._db_factory, self._bus) as tx:
            try:
                class_id = self._classes.insert_class(
                    tx.conn, name=clean_name, grade_order=int(grade_order)
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError(
                    f"Class '{clean_name}' or grade order {grade_order} already exists."
                ) from exc
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="CLASS_CREATED",
                entity_type="school_class",
                entity_id=str(class_id),
                after={"name": clean_name, "grade_order": int(grade_order)},
            )
            return SchoolClass(class_id, clean_name, int(grade_order))

    def list_classes(self) -> list[SchoolClass]:
        """List all configured classes ordered by grade."""
        conn = self._db_factory.open()
        try:
            return self._classes.list_classes(conn)
        finally:
            conn.close()

    def create_section(
        self,
        actor: User | None,
        *,
        class_id: int,
        name: str,
        capacity: int = 60,
    ) -> Section:
        """Add a section (e.g. A, B, C, D) to an existing class."""
        authed = self._guard_setup(actor)
        clean_name = sanitize_text(name, max_length=16).upper()
        if not clean_name:
            raise ValidationError("Section name is required.", field="name")
        if capacity <= 0:
            raise ValidationError("Capacity must be positive.", field="capacity")

        with transaction(self._db_factory, self._bus) as tx:
            try:
                sec_id = self._classes.insert_section(
                    tx.conn, class_id=class_id, name=clean_name, capacity=capacity
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError(f"Section '{clean_name}' already exists for this class.") from exc
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="SECTION_CREATED",
                entity_type="section",
                entity_id=str(sec_id),
                after={"class_id": class_id, "name": clean_name, "capacity": capacity},
            )
            sections = [s for s in self._classes.list_sections(tx.conn, class_id=class_id) if s.id == sec_id]
        return sections[0]

    def list_sections(self, *, class_id: int | None = None) -> list[Section]:
        """List sections across the school or inside one class."""
        conn = self._db_factory.open()
        try:
            return self._classes.list_sections(conn, class_id=class_id)
        finally:
            conn.close()

    def create_subject(
        self,
        actor: User | None,
        *,
        code: str,
        name: str,
        is_elective: bool = False,
        max_marks: int = 100,
    ) -> Subject:
        """Create a subject definition."""
        authed = self._guard_setup(actor)
        clean_code = sanitize_text(code, max_length=16).upper()
        clean_name = sanitize_text(name, max_length=80)
        if not clean_code or not clean_name:
            raise ValidationError("Subject code and name are required.")

        with transaction(self._db_factory, self._bus) as tx:
            try:
                sub_id = self._subjects.insert(
                    tx.conn,
                    code=clean_code,
                    name=clean_name,
                    is_elective=is_elective,
                    max_marks=max_marks,
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError(f"Subject code '{clean_code}' already exists.") from exc
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="SUBJECT_CREATED",
                entity_type="subject",
                entity_id=str(sub_id),
                after={"code": clean_code, "name": clean_name},
            )
            return Subject(sub_id, clean_code, clean_name, is_elective, max_marks)

    def list_subjects(self) -> list[Subject]:
        """Return all configured subjects."""
        conn = self._db_factory.open()
        try:
            return self._subjects.list_all(conn)
        finally:
            conn.close()

    def assign_subject_to_class(
        self, actor: User | None, *, class_id: int, subject_id: int
    ) -> None:
        """Map a subject to a class."""
        authed = self._guard_setup(actor)
        with transaction(self._db_factory, self._bus) as tx:
            self._subjects.assign_to_class(tx.conn, class_id=class_id, subject_id=subject_id)
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="CLASS_SUBJECT_ASSIGNED",
                entity_type="school_class",
                entity_id=str(class_id),
                after={"subject_id": subject_id},
            )

    def list_class_subjects(self, class_id: int) -> list[Subject]:
        """List subjects mapped to a class."""
        conn = self._db_factory.open()
        try:
            return self._subjects.list_for_class(conn, class_id)
        finally:
            conn.close()

    def allocate_teacher(
        self,
        actor: User | None,
        *,
        academic_year_id: int,
        section_id: int,
        subject_id: int,
        teacher_user_id: int,
    ) -> int:
        """Allocate a teacher to teach a subject in a specific section."""
        authed = self._guard_setup(actor)
        with transaction(self._db_factory, self._bus) as tx:
            alloc_id = self._classes.upsert_teacher_allocation(
                tx.conn,
                academic_year_id=academic_year_id,
                section_id=section_id,
                subject_id=subject_id,
                teacher_user_id=teacher_user_id,
            )
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="TEACHER_ALLOCATED",
                entity_type="teacher_allocation",
                entity_id=str(alloc_id),
                after={
                    "section_id": section_id,
                    "subject_id": subject_id,
                    "teacher_user_id": teacher_user_id,
                },
            )
            return alloc_id

    def list_teacher_allocations(self, academic_year_id: int) -> list[TeacherAllocation]:
        """List all teacher allocations for an academic year."""
        conn = self._db_factory.open()
        try:
            return self._classes.list_teacher_allocations(conn, academic_year_id)
        finally:
            conn.close()
    def delete_academic_year(self, actor: User | None, year_id: int) -> None:
        require(actor, Perm.ACADEMIC_SETUP)
        try:
            with transaction(self._db_factory, self._bus) as tx:
                if not self._classes.delete_academic_year(tx.conn, year_id):
                    raise ValidationError("Academic year not found.")
                self._audit.record_in_tx(
                    tx,
                    user_id=actor.id if actor else None,
                    action="ACADEMIC_YEAR_DELETED",
                    entity_type="academic_year",
                    entity_id=str(year_id),
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError("Cannot delete academic year while classes, enrollments, or exams reference it.") from exc

    def delete_class(self, actor: User | None, class_id: int) -> None:
        require(actor, Perm.ACADEMIC_SETUP)
        try:
            with transaction(self._db_factory, self._bus) as tx:
                if not self._classes.delete_class(tx.conn, class_id):
                    raise ValidationError("Class not found.")
                self._audit.record_in_tx(
                    tx,
                    user_id=actor.id if actor else None,
                    action="CLASS_DELETED",
                    entity_type="school_class",
                    entity_id=str(class_id),
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError("Cannot delete class while sections, fee structures, or exams reference it.") from exc

    def delete_section(self, actor: User | None, section_id: int) -> None:
        require(actor, Perm.ACADEMIC_SETUP)
        try:
            with transaction(self._db_factory, self._bus) as tx:
                if not self._classes.delete_section(tx.conn, section_id):
                    raise ValidationError("Section not found.")
                self._audit.record_in_tx(
                    tx,
                    user_id=actor.id if actor else None,
                    action="SECTION_DELETED",
                    entity_type="section",
                    entity_id=str(section_id),
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError("Cannot delete section while students, attendance, or timetable slots exist in it.") from exc

    def delete_subject(self, actor: User | None, subject_id: int) -> None:
        require(actor, Perm.ACADEMIC_SETUP)
        try:
            with transaction(self._db_factory, self._bus) as tx:
                if not self._subjects.delete_subject(tx.conn, subject_id):
                    raise ValidationError("Subject not found.")
                self._audit.record_in_tx(
                    tx,
                    user_id=actor.id if actor else None,
                    action="SUBJECT_DELETED",
                    entity_type="subject",
                    entity_id=str(subject_id),
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError("Cannot delete subject while exams or timetable slots reference it.") from exc
