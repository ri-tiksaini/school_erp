"""Atomic fee collection, partial allocation, credit balance, refund, reversal, and DayBook service."""

from __future__ import annotations

from datetime import date

from core.events import EventBus
from core.exceptions import ConflictError, NotFoundError, PermissionDenied, ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.fee_repository import FeeRepository
from db.repositories.payment_repository import PaymentRepository
from db.repositories.sequence_repository import SequenceRepository
from db.transaction import transaction
from models.payment import DayBook, Receipt
from models.user import User
from security.input_sanitizer import sanitize_text
from services.audit_service import AuditService
from utils.id_generator import format_receipt_no
from utils.validators import validate_iso_date

_VALID_MODES = {"CASH", "UPI", "BANK_TRANSFER", "CHEQUE", "CARD"}


class PaymentService:
    """Enforces atomic BEGIN IMMEDIATE receipt numbering and reversal-only financial integrity."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._fees = FeeRepository()
        self._payments = PaymentRepository()
        self._sequences = SequenceRepository()
        self._audit = AuditService(db_factory, bus)

    def _guard(self, actor: User | None, perm: str, entity_id: str = "*") -> User:
        try:
            require(actor, perm)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor, permission=perm, entity_type="payment", entity_id=entity_id
            )
            raise
        assert actor is not None
        return actor

    def collect(
        self,
        actor: User | None,
        *,
        student_id: int,
        academic_year_id: int,
        amount_paise: int,
        mode: str = "CASH",
        reference_no: str = "",
        fiscal_year: str = "2026-27",
        allocations: dict[int, int] | None = None,
    ) -> Receipt:
        """Collect fee payment atomically, allocate to heads (auto or explicit), and park excess in credit."""
        authed = self._guard(actor, Perm.FEE_COLLECT, entity_id=str(student_id))
        if amount_paise <= 0:
            raise ValidationError("Payment amount must be greater than zero.")
        clean_mode = mode.strip().upper()
        if clean_mode not in _VALID_MODES:
            raise ValidationError(f"Unsupported payment mode: {mode!r}")

        with transaction(self._db_factory, self._bus) as tx:
            ledger_rows = self._fees.list_ledger_rows(
                tx.conn, student_id=student_id, academic_year_id=academic_year_id
            )
            row_by_id = {r.id: r for r in ledger_rows}

            alloc_plan: list[tuple[int, int]] = []
            remaining = int(amount_paise)

            if allocations is not None:
                if sum(allocations.values()) > amount_paise:
                    raise ValidationError("Allocated sum exceeds payment amount.")
                for lid, amt in allocations.items():
                    if amt <= 0:
                        continue
                    row = row_by_id.get(lid)
                    if row is None:
                        raise NotFoundError(f"Fee ledger row {lid} not found for student.")
                    applied = min(amt, row.balance_paise)
                    if applied > 0:
                        alloc_plan.append((lid, applied))
                        remaining -= applied
            else:
                # Auto-allocate FIFO by due_date
                for row in ledger_rows:
                    if remaining <= 0:
                        break
                    if row.balance_paise <= 0:
                        continue
                    applied = min(remaining, row.balance_paise)
                    alloc_plan.append((row.id, applied))
                    remaining -= applied

            credit_added = remaining
            seq, _ = self._sequences.next_block(
                tx.conn, seq_key="receipt_no", fiscal_year=fiscal_year, count=1
            )
            receipt_no = format_receipt_no(fiscal_year, seq)

            payment_id = self._payments.insert_payment(
                tx.conn,
                receipt_no=receipt_no,
                student_id=student_id,
                academic_year_id=academic_year_id,
                amount_paise=int(amount_paise),
                credit_delta_paise=credit_added,
                mode=clean_mode,
                reference_no=sanitize_text(reference_no, max_length=80),
                entry_type="PAYMENT",
                reversed_payment_id=None,
                reason=None,
                collected_by_user_id=authed.id,
            )
            for lid, applied in alloc_plan:
                self._payments.insert_allocation(
                    tx.conn, payment_id=payment_id, ledger_id=lid, amount_paise=applied
                )
                self._fees.add_paid_paise(tx.conn, lid, applied)

            if credit_added > 0:
                self._fees.adjust_credit_balance(tx.conn, student_id, credit_added)

            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="PAYMENT_COLLECTED",
                entity_type="payment",
                entity_id=receipt_no,
                after={
                    "student_id": student_id,
                    "amount_paise": amount_paise,
                    "credit_added_paise": credit_added,
                    "mode": clean_mode,
                },
            )
            tx.after_commit(
                "payment.created",
                payment_id=payment_id,
                receipt_no=receipt_no,
                student_id=student_id,
            )
            receipt = self._payments.get_by_id(tx.conn, payment_id)

        assert receipt is not None
        return receipt

    def apply_credit(
        self,
        actor: User | None,
        *,
        student_id: int,
        academic_year_id: int,
        fiscal_year: str = "2026-27",
    ) -> Receipt | None:
        """Apply available student credit balance to open fee heads without taking new cash."""
        authed = self._guard(actor, Perm.FEE_COLLECT, entity_id=str(student_id))

        with transaction(self._db_factory, self._bus) as tx:
            credit = self._fees.get_credit_balance(tx.conn, student_id)
            if credit <= 0:
                return None
            ledger_rows = self._fees.list_ledger_rows(
                tx.conn, student_id=student_id, academic_year_id=academic_year_id
            )
            remaining = credit
            alloc_plan: list[tuple[int, int]] = []
            for row in ledger_rows:
                if remaining <= 0:
                    break
                if row.balance_paise <= 0:
                    continue
                applied = min(remaining, row.balance_paise)
                alloc_plan.append((row.id, applied))
                remaining -= applied

            used = credit - remaining
            if used <= 0:
                return None

            seq, _ = self._sequences.next_block(
                tx.conn, seq_key="credit_apply_no", fiscal_year=fiscal_year, count=1
            )
            voucher_no = f"CRAP/{fiscal_year}/{seq:06d}"
            payment_id = self._payments.insert_payment(
                tx.conn,
                receipt_no=voucher_no,
                student_id=student_id,
                academic_year_id=academic_year_id,
                amount_paise=0,
                credit_delta_paise=-used,
                mode="CREDIT_APPLIED",
                reference_no="",
                entry_type="CREDIT_APPLY",
                reversed_payment_id=None,
                reason="Applied advance credit to open fee heads",
                collected_by_user_id=authed.id,
            )
            for lid, applied in alloc_plan:
                self._payments.insert_allocation(
                    tx.conn, payment_id=payment_id, ledger_id=lid, amount_paise=applied
                )
                self._fees.add_paid_paise(tx.conn, lid, applied)
            self._fees.adjust_credit_balance(tx.conn, student_id, -used)
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="CREDIT_APPLIED",
                entity_type="payment",
                entity_id=voucher_no,
                after={"student_id": student_id, "applied_paise": used},
            )
            return self._payments.get_by_id(tx.conn, payment_id)

    def refund(
        self,
        actor: User | None,
        *,
        student_id: int,
        academic_year_id: int,
        amount_paise: int,
        mode: str = "BANK_TRANSFER",
        reason: str = "Advance/TC refund",
        fiscal_year: str = "2026-27",
    ) -> Receipt:
        """Refund part or all of a student's credit balance with a negative refund voucher."""
        authed = self._guard(actor, Perm.FEE_REFUND, entity_id=str(student_id))
        if amount_paise <= 0:
            raise ValidationError("Refund amount must be positive.")
        clean_mode = mode.strip().upper()
        if clean_mode not in _VALID_MODES:
            raise ValidationError(f"Unsupported refund mode: {mode!r}")

        with transaction(self._db_factory, self._bus) as tx:
            credit = self._fees.get_credit_balance(tx.conn, student_id)
            if amount_paise > credit:
                raise ValidationError(
                    f"Refund ({amount_paise}) exceeds available credit balance ({credit})."
                )
            seq, _ = self._sequences.next_block(
                tx.conn, seq_key="refund_no", fiscal_year=fiscal_year, count=1
            )
            voucher_no = f"RFND/{fiscal_year}/{seq:06d}"
            payment_id = self._payments.insert_payment(
                tx.conn,
                receipt_no=voucher_no,
                student_id=student_id,
                academic_year_id=academic_year_id,
                amount_paise=-int(amount_paise),
                credit_delta_paise=-int(amount_paise),
                mode=clean_mode,
                reference_no="",
                entry_type="REFUND",
                reversed_payment_id=None,
                reason=sanitize_text(reason, max_length=250),
                collected_by_user_id=authed.id,
            )
            self._fees.adjust_credit_balance(tx.conn, student_id, -int(amount_paise))
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="FEE_REFUNDED",
                entity_type="payment",
                entity_id=voucher_no,
                after={"student_id": student_id, "refund_paise": amount_paise},
                reason=reason,
            )
            voucher = self._payments.get_by_id(tx.conn, payment_id)

        assert voucher is not None
        return voucher

    def cancel_receipt(
        self,
        actor: User | None,
        *,
        receipt_no: str,
        reason: str,
        fiscal_year: str = "2026-27",
    ) -> Receipt:
        """Reverse a payment receipt via a linked negative counter-entry (never deletes rows)."""
        authed = self._guard(actor, Perm.RECEIPT_CANCEL, entity_id=receipt_no)
        clean_reason = sanitize_text(reason, max_length=250)
        if len(clean_reason) < 3:
            raise ValidationError("Cancellation reason is required.", field="reason")

        with transaction(self._db_factory, self._bus) as tx:
            orig = self._payments.get_by_receipt_no(tx.conn, receipt_no)
            if orig is None:
                raise NotFoundError(f"Receipt '{receipt_no}' not found.")
            if orig.entry_type != "PAYMENT":
                raise ConflictError("Only PAYMENT receipts can be cancelled.")
            if self._payments.is_already_reversed(tx.conn, orig.id):
                raise ConflictError(f"Receipt '{receipt_no}' has already been cancelled.")

            current_credit = self._fees.get_credit_balance(tx.conn, orig.student_id)
            if orig.credit_delta_paise > current_credit:
                raise ConflictError(
                    "Cannot cancel receipt because its advance credit has already been refunded or applied."
                )

            seq, _ = self._sequences.next_block(
                tx.conn, seq_key="reversal_no", fiscal_year=fiscal_year, count=1
            )
            rev_no = f"REV/{fiscal_year}/{seq:06d}"
            rev_id = self._payments.insert_payment(
                tx.conn,
                receipt_no=rev_no,
                student_id=orig.student_id,
                academic_year_id=orig.academic_year_id,
                amount_paise=-orig.amount_paise,
                credit_delta_paise=-orig.credit_delta_paise,
                mode=orig.mode,
                reference_no=orig.receipt_no,
                entry_type="REVERSAL",
                reversed_payment_id=orig.id,
                reason=clean_reason,
                collected_by_user_id=authed.id,
            )
            for alloc in orig.allocations:
                self._payments.insert_allocation(
                    tx.conn,
                    payment_id=rev_id,
                    ledger_id=alloc.ledger_id,
                    amount_paise=-alloc.amount_paise,
                )
                self._fees.add_paid_paise(tx.conn, alloc.ledger_id, -alloc.amount_paise)

            if orig.credit_delta_paise > 0:
                self._fees.adjust_credit_balance(tx.conn, orig.student_id, -orig.credit_delta_paise)

            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="RECEIPT_CANCELLED",
                entity_type="payment",
                entity_id=rev_no,
                after={"reversed_receipt_no": orig.receipt_no, "amount_paise": -orig.amount_paise},
                reason=clean_reason,
            )
            tx.after_commit("payment.reversed", receipt_no=rev_no, student_id=orig.student_id)
            reversal = self._payments.get_by_id(tx.conn, rev_id)

        assert reversal is not None
        return reversal

    def day_book(self, actor: User | None, *, target_date: str | None = None) -> DayBook:
        """Return cashier closing summary grouped by payment mode."""
        self._guard(actor, Perm.FEE_VIEW)
        day = (
            validate_iso_date(target_date, field="target_date", required=True)
            if target_date
            else date.today().isoformat()
        )
        assert day is not None
        conn = self._db_factory.open()
        try:
            return self._payments.day_book(conn, day)
        finally:
            conn.close()
