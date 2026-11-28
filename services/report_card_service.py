"""Prepares report card data payloads (results + competition ranks) for printing workers."""

from __future__ import annotations

from core.events import EventBus
from core.exceptions import PermissionDenied
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from models.mark import ClassRank, ExamResult
from models.user import User
from services.audit_service import AuditService
from services.grading_service import GradingService


class ReportCardService:
    """Computes RBAC-guarded report card payloads (zero printing/ imports in services/)."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._grading = GradingService(db_factory)
        self._audit = AuditService(db_factory, bus)

    def prepare_section_cards(
        self,
        actor: User | None,
        *,
        exam_id: int,
        academic_year_id: int,
        section_id: int,
    ) -> list[tuple[ExamResult, ClassRank | None]]:
        """Authorize and assemble (ExamResult, ClassRank) pairs for an entire section."""
        try:
            require(actor, Perm.REPORT_CARD_GENERATE)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor,
                permission=Perm.REPORT_CARD_GENERATE,
                entity_type="report_card",
                entity_id=f"{exam_id}:{section_id}",
            )
            raise

        results = self._grading.compute_section_results(
            actor, exam_id=exam_id, academic_year_id=academic_year_id, section_id=section_id
        )
        ranks = {
            r.student_id: r
            for r in self._grading.class_ranks(
                actor, exam_id=exam_id, academic_year_id=academic_year_id, section_id=section_id
            )
        }
        return [(res, ranks.get(res.student_id)) for res in results]
