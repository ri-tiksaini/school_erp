"""Year-end student promotion service with dry-run preview, single-tx execute, fee carry-forward, and 24h rollback."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection
from datetime import date, datetime, timedelta, timezone

from core.events import EventBus
from core.exceptions import ConflictError, NotFoundError, PermissionDenied, ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.promotion_repository import PromotionRepository
from db.transaction import transaction
from models.promotion import PromotionBatchResult, PromotionItemPreview, PromotionPlan
from models.student import Student
from models.user import User
from services.audit_service import AuditService


class PromotionService:
    """Promotes an entire school atomically, carries unpaid fees forward, and supports 24h rollback."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._repo = PromotionRepository()
        self._audit = AuditService(db_factory, bus)

    def _guard(self, actor: User | None) -> User:
        try:
            require(actor, Perm.PROMOTION_RUN)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor, permission=Perm.PROMOTION_RUN, entity_type="promotion"
            )
            raise
        assert actor is not None
        return actor

    def preview(
        self,
        actor: User | None,
        *,
        from_year_id: int,
        to_year_id: int,
        hold_back_student_ids: Collection[int] = (),
    ) -> PromotionPlan:
        """Dry-run promotion showing every student's destination section and carried-forward fee balance."""
        self._guard(actor)
        if from_year_id == to_year_id:
            raise ValidationError("Source and target academic years must be different.")
        held_set = set(hold_back_student_ids)

        conn = self._db_factory.open()
        try:
            enrollments = self._repo.active_enrollments_with_dues(conn, from_year_id)
            section_map = self._repo.sections_by_grade_and_name(conn)
        finally:
            conn.close()

        items: list[PromotionItemPreview] = []
        promoted_cnt = graduated_cnt = held_cnt = carry_total = 0

        for r in enrollments:
            sid = int(r["student_id"])
            grade = int(r["grade_order"])
            sec_name = str(r["section_name"])
            from_sec_id = int(r["section_id"])
            from_label = f"{r['class_name']}-{sec_name}"
            due = max(0, int(r["due_paise"]))

            if sid in held_set:
                action = "HELD_BACK"
                to_sec_id: int | None = from_sec_id
                to_label = from_label
                held_cnt += 1
            else:
                next_dest = section_map.get((grade + 1, sec_name))
                if next_dest is None:
                    action = "GRADUATED"
                    to_sec_id = None
                    to_label = "ALUMNI"
                    graduated_cnt += 1
                else:
                    action = "PROMOTED"
                    to_sec_id, to_label = next_dest
                    promoted_cnt += 1

            carry_total += due
            items.append(
                PromotionItemPreview(
                    student_id=sid,
                    admission_no=str(r["admission_no"]),
                    full_name=str(r["full_name"]),
                    old_enrollment_id=int(r["enrollment_id"]),
                    from_section_id=from_sec_id,
                    from_section_label=from_label,
                    action=action,
                    to_section_id=to_sec_id,
                    to_section_label=to_label,
                    carry_forward_paise=due,
                )
            )

        return PromotionPlan(
            from_year_id=from_year_id,
            to_year_id=to_year_id,
            items=tuple(items),
            promoted_count=promoted_cnt,
            graduated_count=graduated_cnt,
            held_back_count=held_cnt,
            carry_forward_total_paise=carry_total,
        )

    def execute(
        self, actor: User | None, plan: PromotionPlan, *, effective_date: str | None = None
    ) -> PromotionBatchResult:
        """Execute a PromotionPlan in one atomic transaction (handles 5,000+ students cleanly)."""
        authed = self._guard(actor)
        if not plan.items:
            raise ValidationError("Promotion plan has no students to promote.")
        eff_date = effective_date or date.today().isoformat()

        with transaction(self._db_factory, self._bus) as tx:
            batch_id, executed_at = self._repo.insert_batch(
                tx.conn,
                from_year_id=plan.from_year_id,
                to_year_id=plan.to_year_id,
                promoted_count=plan.promoted_count,
                graduated_count=plan.graduated_count,
                held_back_count=plan.held_back_count,
                carry_forward_total_paise=plan.carry_forward_total_paise,
                user_id=authed.id,
            )
            self._repo.mark_enrollments_completed(
                tx.conn,
                enrollment_ids=[item.old_enrollment_id for item in plan.items],
                ended_on=eff_date,
            )

            next_roll: dict[int, int] = defaultdict(int)
            item_rows: list[tuple[object, ...]] = []
            grad_student_ids: list[int] = []

            for item in plan.items:
                new_enr_id: int | None = None
                cf_ledger_id: int | None = None

                if item.action == "GRADUATED":
                    grad_student_ids.append(item.student_id)
                elif item.to_section_id is not None:
                    next_roll[item.to_section_id] += 1
                    new_enr_id = self._repo.insert_promoted_enrollment(
                        tx.conn,
                        student_id=item.student_id,
                        academic_year_id=plan.to_year_id,
                        section_id=item.to_section_id,
                        roll_no=next_roll[item.to_section_id],
                        enrolled_on=eff_date,
                    )

                if item.carry_forward_paise > 0:
                    cf_ledger_id = self._repo.insert_carry_forward_ledger(
                        tx.conn,
                        student_id=item.student_id,
                        academic_year_id=plan.to_year_id,
                        due_date=eff_date,
                        amount_paise=item.carry_forward_paise,
                    )

                item_rows.append(
                    (
                        batch_id,
                        item.student_id,
                        item.old_enrollment_id,
                        new_enr_id,
                        cf_ledger_id,
                        item.action,
                        item.carry_forward_paise,
                    )
                )

            self._repo.mark_students_alumni(tx.conn, grad_student_ids)
            self._repo.bulk_insert_items(tx.conn, item_rows)
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="PROMOTION_EXECUTED",
                entity_type="promotion_batch",
                entity_id=str(batch_id),
                after={
                    "promoted": plan.promoted_count,
                    "graduated": plan.graduated_count,
                    "held_back": plan.held_back_count,
                    "carry_forward_paise": plan.carry_forward_total_paise,
                },
            )
            tx.after_commit("promotion.executed", batch_id=batch_id)

        return PromotionBatchResult(
            batch_id=batch_id,
            from_year_id=plan.from_year_id,
            to_year_id=plan.to_year_id,
            promoted_count=plan.promoted_count,
            graduated_count=plan.graduated_count,
            held_back_count=plan.held_back_count,
            carry_forward_total_paise=plan.carry_forward_total_paise,
            executed_at=executed_at,
        )

    def rollback(
        self, actor: User | None, batch_id: int, *, now: datetime | None = None
    ) -> None:
        """Undo a promotion batch cleanly within 24 hours of execution."""
        authed = self._guard(actor)
        current_dt = now or datetime.now(timezone.utc)

        with transaction(self._db_factory, self._bus) as tx:
            batch = self._repo.get_batch(tx.conn, batch_id)
            if batch is None:
                raise NotFoundError(f"Promotion batch {batch_id} not found.")
            if batch["status"] == "ROLLED_BACK":
                raise ConflictError("This promotion batch has already been rolled back.")

            exec_dt = datetime.strptime(str(batch["executed_at"]), "%Y-%m-%dT%H:%M:%SZ").replace(
                tzinfo=timezone.utc
            )
            if (current_dt - exec_dt) > timedelta(hours=24):
                raise ConflictError("Promotion rollback window (24 hours) has expired.")

            items = self._repo.list_batch_items(tx.conn, batch_id)
            self._repo.rollback_batch_rows(tx.conn, batch_id=batch_id, items=items)
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="PROMOTION_ROLLED_BACK",
                entity_type="promotion_batch",
                entity_id=str(batch_id),
            )
            tx.after_commit("promotion.rolled_back", batch_id=batch_id)

    def list_alumni(self, actor: User | None) -> list[Student]:
        require(actor, Perm.STUDENT_VIEW)
        conn = self._db_factory.open()
        try:
            return self._repo.list_alumni(conn)
        finally:
            conn.close()
