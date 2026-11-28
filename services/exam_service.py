"""RBAC-enforced exam setup and validated bulk marks entry service."""

from __future__ import annotations

from collections.abc import Sequence
import sqlite3

from core.events import EventBus
from core.exceptions import ConflictError, NotFoundError, PermissionDenied, ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.exam_repository import ExamRepository
from db.repositories.mark_repository import MarkRepository
from db.transaction import transaction
from models.exam import Exam, ExamSubject
from models.mark import MarkEntry
from models.user import User
from security.input_sanitizer import sanitize_text
from services.audit_service import AuditService
from services.grading_service import SCHEMES
from utils.validators import validate_iso_date


class ExamService:
    """Manages exam definitions, subject max marks, and validated bulk marks entry."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._exams = ExamRepository()
        self._marks = MarkRepository()
        self._audit = AuditService(db_factory, bus)

    def _guard(self, actor: User | None, perm: str, entity_id: str = "*") -> User:
        try:
            require(actor, perm)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor, permission=perm, entity_type="exam", entity_id=entity_id
            )
            raise
        assert actor is not None
        return actor

    def create_exam(
        self,
        actor: User | None,
        *,
        academic_year_id: int,
        name: str,
        term: str = "Term 1",
        start_date: str | None = None,
        end_date: str | None = None,
        grading_scheme: str = "CBSE_10",
        best_of_n: int | None = None,
    ) -> Exam:
        """Create a new exam for an academic year."""
        authed = self._guard(actor, Perm.EXAM_MANAGE)
        clean_name = sanitize_text(name, max_length=100)
        if len(clean_name) < 2:
            raise ValidationError("Exam name is required.", field="name")
        if grading_scheme not in SCHEMES:
            raise ValidationError(f"Unsupported grading scheme: {grading_scheme!r}")
        s_date = validate_iso_date(start_date, field="start_date", required=False)
        e_date = validate_iso_date(end_date, field="end_date", required=False)

        with transaction(self._db_factory, self._bus) as tx:
            try:
                exam_id = self._exams.insert_exam(
                    tx.conn,
                    academic_year_id=academic_year_id,
                    name=clean_name,
                    term=sanitize_text(term, max_length=40) or "Term 1",
                    start_date=s_date,
                    end_date=e_date,
                    grading_scheme=grading_scheme,
                    best_of_n=best_of_n,
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError(f"Exam '{clean_name}' already exists in this academic year.") from exc

            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="EXAM_CREATED",
                entity_type="exam",
                entity_id=str(exam_id),
                after={"name": clean_name, "grading_scheme": grading_scheme, "best_of_n": best_of_n},
            )
            exam = self._exams.get_by_id(tx.conn, exam_id)
        assert exam is not None
        return exam

    def configure_subject(
        self,
        actor: User | None,
        *,
        exam_id: int,
        class_id: int,
        subject_id: int,
        max_theory: float = 80.0,
        max_practical: float = 20.0,
        pass_marks: float = 33.0,
    ) -> int:
        """Set max theory/practical marks and pass threshold for a subject in an exam."""
        authed = self._guard(actor, Perm.EXAM_MANAGE, entity_id=str(exam_id))
        if max_theory < 0 or max_practical < 0 or (max_theory + max_practical) <= 0:
            raise ValidationError("Total maximum marks must be positive.")
        if pass_marks < 0 or pass_marks > (max_theory + max_practical):
            raise ValidationError("Pass marks must be between 0 and total maximum marks.")

        with transaction(self._db_factory, self._bus) as tx:
            es_id = self._exams.upsert_exam_subject(
                tx.conn,
                exam_id=exam_id,
                class_id=class_id,
                subject_id=subject_id,
                max_theory=max_theory,
                max_practical=max_practical,
                pass_marks=pass_marks,
            )
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="EXAM_SUBJECT_CONFIGURED",
                entity_type="exam_subject",
                entity_id=str(es_id),
                after={"exam_id": exam_id, "class_id": class_id, "subject_id": subject_id},
            )
            return es_id

    def list_exams(self, academic_year_id: int) -> list[Exam]:
        """List exams in an academic year."""
        conn = self._db_factory.open()
        try:
            return self._exams.list_by_year(conn, academic_year_id)
        finally:
            conn.close()

    def list_exam_subjects(self, *, exam_id: int, class_id: int) -> list[ExamSubject]:
        """List configured subjects for a class in an exam."""
        conn = self._db_factory.open()
        try:
            return self._exams.list_exam_subjects(conn, exam_id=exam_id, class_id=class_id)
        finally:
            conn.close()

    def enter_marks_bulk(
        self,
        actor: User | None,
        *,
        exam_id: int,
        class_id: int,
        entries: Sequence[MarkEntry],
    ) -> int:
        """Validate bounds and bulk-upsert marks for an exam in one atomic transaction."""
        authed = self._guard(actor, Perm.MARKS_ENTER, entity_id=str(exam_id))
        if not entries:
            raise ValidationError("At least one mark entry is required.")

        with transaction(self._db_factory, self._bus) as tx:
            if self._exams.get_by_id(tx.conn, exam_id) is None:
                raise NotFoundError(f"Exam {exam_id} not found.")
            limits = {
                es.subject_id: es
                for es in self._exams.list_exam_subjects(tx.conn, exam_id=exam_id, class_id=class_id)
            }

            rows: list[tuple[int, int, float, float, int, str]] = []
            for entry in entries:
                es = limits.get(entry.subject_id)
                if es is None:
                    raise ValidationError(
                        f"Subject {entry.subject_id} is not configured for this exam/class."
                    )
                if not entry.is_absent:
                    if not (0.0 <= entry.theory_marks <= es.max_theory):
                        raise ValidationError(
                            f"Theory marks {entry.theory_marks} out of range 0..{es.max_theory} for {es.subject_code}."
                        )
                    if not (0.0 <= entry.practical_marks <= es.max_practical):
                        raise ValidationError(
                            f"Practical marks {entry.practical_marks} out of range 0..{es.max_practical} for {es.subject_code}."
                        )
                rows.append(
                    (
                        entry.student_id,
                        entry.subject_id,
                        0.0 if entry.is_absent else float(entry.theory_marks),
                        0.0 if entry.is_absent else float(entry.practical_marks),
                        1 if entry.is_absent else 0,
                        sanitize_text(entry.remarks, max_length=120),
                    )
                )

            count = self._marks.upsert_bulk(
                tx.conn, exam_id=exam_id, entered_by_user_id=authed.id, entries=rows
            )
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="MARKS_ENTERED",
                entity_type="exam",
                entity_id=str(exam_id),
                after={"class_id": class_id, "entries_count": count},
            )
            tx.after_commit("marks.entered", exam_id=exam_id, count=count)
            return count
    def delete_exam(self, actor: User | None, exam_id: int) -> None:
        require(actor, Perm.EXAM_MANAGE)
        try:
            with transaction(self._db_factory, self._bus) as tx:
                if not self._exams.delete_exam(tx.conn, exam_id):
                    raise ValidationError("Exam not found.")
                self._audit.record_in_tx(
                    tx,
                    user_id=actor.id if actor else None,
                    action="EXAM_DELETED",
                    entity_type="exam",
                    entity_id=str(exam_id),
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError("Cannot delete exam because marks have already been entered for it.") from exc
