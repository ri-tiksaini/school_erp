"""RBAC-enforced fee structure, ledger, idempotent late-fee, waiver, and TC proration service."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
import sqlite3

from core.events import EventBus
from core.exceptions import ConflictError, NotFoundError, PermissionDenied, ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.fee_repository import FeeRepository
from db.repositories.payment_repository import PaymentRepository
from db.transaction import transaction
from models.fee import FeeDefaulter, FeeHeadInput, FeeLedger, FeeStructure
from models.user import User
from security.input_sanitizer import sanitize_text
from services.audit_service import AuditService
from utils.validators import validate_iso_date


class FeeService:
    """Manages fee billing, concessions, mid-year proration, late fees, and defaulters in integer paise."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._fees = FeeRepository()
        self._payments = PaymentRepository()
        self._audit = AuditService(db_factory, bus)

    def _guard(self, actor: User | None, perm: str, entity_id: str = "*") -> User:
        try:
            require(actor, perm)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor, permission=perm, entity_type="fee", entity_id=entity_id
            )
            raise
        assert actor is not None
        return actor

    def build_structure(
        self,
        actor: User | None,
        *,
        academic_year_id: int,
        class_id: int,
        name: str,
        components: Sequence[FeeHeadInput],
    ) -> FeeStructure:
        """Define a reusable class fee structure with integer-paise heads."""
        authed = self._guard(actor, Perm.FEE_STRUCTURE_MANAGE)
        clean_name = sanitize_text(name, max_length=100)
        if not clean_name or not components:
            raise ValidationError("Structure name and at least one fee component are required.")

        with transaction(self._db_factory, self._bus) as tx:
            try:
                struct_id = self._fees.insert_structure(
                    tx.conn, academic_year_id=academic_year_id, class_id=class_id, name=clean_name
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError(f"Fee structure '{clean_name}' already exists for this class.") from exc

            for comp in components:
                if comp.amount_paise < 0:
                    raise ValidationError("Fee component amount cannot be negative.")
                due = validate_iso_date(comp.due_date, field="due_date", required=True)
                assert due is not None
                self._fees.insert_head(
                    tx.conn,
                    structure_id=struct_id,
                    head_name=sanitize_text(comp.head_name, max_length=80),
                    amount_paise=int(comp.amount_paise),
                    due_date=due,
                    late_fee_per_day_paise=int(comp.late_fee_per_day_paise),
                    is_proratable=comp.is_proratable,
                )

            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="FEE_STRUCTURE_CREATED",
                entity_type="fee_structure",
                entity_id=str(struct_id),
                after={"name": clean_name, "class_id": class_id, "heads": len(components)},
            )
            structure = self._fees.get_structure(tx.conn, struct_id)
        assert structure is not None
        return structure

    def list_structures(self, academic_year_id: int) -> list[FeeStructure]:
        conn = self._db_factory.open()
        try:
            return self._fees.list_structures(conn, academic_year_id)
        finally:
            conn.close()

    def assign_to_student(
        self,
        actor: User | None,
        *,
        student_id: int,
        structure_id: int,
        concessions_by_head: dict[str, int] | None = None,
    ) -> FeeLedger:
        """Create head-wise ledger rows for a student from a fee structure."""
        authed = self._guard(actor, Perm.FEE_STRUCTURE_MANAGE, entity_id=str(student_id))
        concessions = concessions_by_head or {}

        with transaction(self._db_factory, self._bus) as tx:
            structure = self._fees.get_structure(tx.conn, structure_id)
            if structure is None:
                raise NotFoundError(f"Fee structure {structure_id} not found.")

            for head in structure.heads:
                conc = int(concessions.get(head.head_name, 0))
                if conc < 0 or conc > head.amount_paise:
                    raise ValidationError(
                        f"Concession for {head.head_name} must be between 0 and {head.amount_paise}."
                    )
                self._fees.insert_ledger_row(
                    tx.conn,
                    student_id=student_id,
                    academic_year_id=structure.academic_year_id,
                    head_id=head.id,
                    head_name=head.head_name,
                    due_date=head.due_date,
                    billed_paise=head.amount_paise,
                    concession_paise=conc,
                    late_fee_per_day_paise=head.late_fee_per_day_paise,
                    is_proratable=head.is_proratable,
                )

            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="FEE_ASSIGNED",
                entity_type="student",
                entity_id=str(student_id),
                after={"structure_id": structure_id, "heads": len(structure.heads)},
            )
            academic_year_id = structure.academic_year_id

        return self.ledger(authed, student_id=student_id, academic_year_id=academic_year_id)

    def prorate_on_exit(
        self,
        actor: User | None,
        *,
        student_id: int,
        academic_year_id: int,
        remaining_fraction_num: int,
        remaining_fraction_den: int,
        reason: str,
    ) -> int:
        """Waive the unused portion of proratable heads on mid-year TC exit (integer-safe)."""
        authed = self._guard(actor, Perm.FEE_WAIVE, entity_id=str(student_id))
        if remaining_fraction_den <= 0 or not (0 <= remaining_fraction_num <= remaining_fraction_den):
            raise ValidationError("Invalid proration fraction.")

        total_waived = 0
        with transaction(self._db_factory, self._bus) as tx:
            rows = self._fees.list_ledger_rows(
                tx.conn, student_id=student_id, academic_year_id=academic_year_id
            )
            for row in rows:
                if not row.is_proratable or row.balance_paise <= 0:
                    continue
                waive_amt = (row.billed_paise * remaining_fraction_num) // remaining_fraction_den
                waive_amt = min(waive_amt, row.balance_paise)
                if waive_amt > 0:
                    self._fees.add_concession_paise(tx.conn, row.id, waive_amt)
                    total_waived += waive_amt

            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="FEE_PRORATED_EXIT",
                entity_type="student",
                entity_id=str(student_id),
                after={"total_waived_paise": total_waived},
                reason=sanitize_text(reason, max_length=200),
            )
        return total_waived

    def apply_late_fee(self, actor: User | None, *, as_of_date: str) -> int:
        """Idempotently accrue daily late fees on overdue balances up to as_of_date (never double-charges)."""
        authed = self._guard(actor, Perm.FEE_STRUCTURE_MANAGE, entity_id=as_of_date)
        as_of = validate_iso_date(as_of_date, field="as_of_date", required=True)
        assert as_of is not None
        as_of_dt = date.fromisoformat(as_of)

        total_added = 0
        with transaction(self._db_factory, self._bus) as tx:
            overdue = self._fees.list_overdue_ledgers(tx.conn, as_of)
            for row in overdue:
                base_date = date.fromisoformat(row.late_fee_applied_date or row.due_date)
                days_delta = (as_of_dt - base_date).days
                if days_delta <= 0:
                    continue
                fee_paise = days_delta * row.late_fee_per_day_paise
                if fee_paise > 0:
                    self._fees.add_billed_paise(
                        tx.conn, row.id, fee_paise, late_fee_applied_date=as_of
                    )
                    total_added += fee_paise

            if total_added > 0:
                self._audit.record_in_tx(
                    tx,
                    user_id=authed.id,
                    action="LATE_FEE_APPLIED",
                    entity_type="fee_ledger",
                    entity_id=as_of,
                    after={"total_added_paise": total_added},
                )
        return total_added

    def waive(
        self,
        actor: User | None,
        *,
        ledger_id: int,
        amount_paise: int,
        reason: str,
    ) -> None:
        """Grant an audited fee waiver/concession capped at the head's remaining balance."""
        authed = self._guard(actor, Perm.FEE_WAIVE, entity_id=str(ledger_id))
        if amount_paise <= 0:
            raise ValidationError("Waiver amount must be positive.")
        clean_reason = sanitize_text(reason, max_length=250)
        if len(clean_reason) < 3:
            raise ValidationError("Waiver reason is required.", field="reason")

        with transaction(self._db_factory, self._bus) as tx:
            row = self._fees.get_ledger_row(tx.conn, ledger_id)
            if row is None:
                raise NotFoundError(f"Fee ledger row {ledger_id} not found.")
            if amount_paise > row.balance_paise:
                raise ValidationError(
                    f"Waiver ({amount_paise}) exceeds remaining balance ({row.balance_paise})."
                )
            self._fees.add_concession_paise(tx.conn, ledger_id, amount_paise)
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="FEE_WAIVED",
                entity_type="fee_ledger",
                entity_id=str(ledger_id),
                after={"waived_paise": amount_paise, "student_id": row.student_id},
                reason=clean_reason,
            )

    def ledger(self, actor: User | None, *, student_id: int, academic_year_id: int) -> FeeLedger:
        """Compute a student's complete head-wise ledger and credit balance in integer paise."""
        self._guard(actor, Perm.FEE_VIEW, entity_id=str(student_id))
        conn = self._db_factory.open()
        try:
            rows = tuple(
                self._fees.list_ledger_rows(
                    conn, student_id=student_id, academic_year_id=academic_year_id
                )
            )
            credit = self._fees.get_credit_balance(conn, student_id)
            net_cash = self._payments.net_cash_collected_for_student(
                conn, student_id=student_id, academic_year_id=academic_year_id
            )
        finally:
            conn.close()

        total_billed = sum(r.billed_paise for r in rows)
        total_conc = sum(r.concession_paise for r in rows)
        total_paid_heads = sum(r.paid_paise for r in rows)
        total_balance = sum(r.balance_paise for r in rows)

        return FeeLedger(
            student_id=student_id,
            academic_year_id=academic_year_id,
            rows=rows,
            total_billed_paise=total_billed,
            total_concession_paise=total_conc,
            total_paid_on_heads_paise=total_paid_heads,
            total_balance_paise=total_balance,
            credit_balance_paise=credit,
            net_cash_collected_paise=net_cash,
        )

    def total_due(self, actor: User | None, *, student_id: int, academic_year_id: int) -> int:
        """Return net balance due in integer paise."""
        return self.ledger(actor, student_id=student_id, academic_year_id=academic_year_id).total_balance_paise

    def defaulters_report(
        self,
        actor: User | None,
        *,
        academic_year_id: int,
        min_balance_paise: int = 1,
        as_of_date: str | None = None,
        class_id: int | None = None,
    ) -> list[FeeDefaulter]:
        """List students with overdue balances >= min_balance_paise."""
        self._guard(actor, Perm.FEE_VIEW)
        as_of = (
            validate_iso_date(as_of_date, field="as_of_date", required=True)
            if as_of_date
            else date.today().isoformat()
        )
        assert as_of is not None
        conn = self._db_factory.open()
        try:
            return self._fees.list_defaulters(
                conn,
                academic_year_id=academic_year_id,
                min_balance_paise=min_balance_paise,
                as_of_date=as_of,
                class_id=class_id,
            )
        finally:
            conn.close()
    def delete_structure(self, actor: User | None, structure_id: int) -> None:
        require(actor, Perm.FEE_STRUCTURE_MANAGE)
        try:
            with transaction(self._db_factory, self._bus) as tx:
                if not self._fees.delete_structure(tx.conn, structure_id):
                    raise ValidationError("Fee structure not found.")
                self._audit.record_in_tx(
                    tx,
                    user_id=actor.id if actor else None,
                    action="FEE_STRUCTURE_DELETED",
                    entity_type="fee_structure",
                    entity_id=str(structure_id),
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError("Cannot delete fee structure because student fee ledgers reference it.") from exc
