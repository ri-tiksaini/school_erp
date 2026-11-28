"""Integer-paise monthly payroll engine producing immutable historical payslip snapshots."""

from __future__ import annotations

import calendar
import sqlite3

from core.events import EventBus
from core.exceptions import ConflictError, NotFoundError, PermissionDenied, ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.payroll_repository import PayrollRepository
from db.transaction import transaction
from models.payroll import PayrollRun, Payslip
from models.user import User
from services.audit_service import AuditService


class PayrollService:
    """Computes monthly staff salaries in integer paise and snapshots immutable payslips."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._repo = PayrollRepository()
        self._audit = AuditService(db_factory, bus)

    def _guard_payroll(self, actor: User | None, entity_id: str = "*") -> User:
        try:
            require(actor, Perm.PAYROLL_RUN)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor, permission=Perm.PAYROLL_RUN, entity_type="payroll", entity_id=entity_id
            )
            raise
        assert actor is not None
        return actor

    def set_salary_structure(
        self,
        actor: User | None,
        *,
        staff_id: int,
        basic_paise: int,
        allowances_paise: int = 0,
        deductions_paise: int = 0,
    ) -> None:
        """Configure a staff member's monthly compensation components in integer paise."""
        authed = self._guard_payroll(actor, entity_id=str(staff_id))
        if basic_paise < 0 or allowances_paise < 0 or deductions_paise < 0:
            raise ValidationError("Salary components cannot be negative.")
        with transaction(self._db_factory, self._bus) as tx:
            self._repo.upsert_salary(
                tx.conn,
                staff_id=staff_id,
                basic_paise=int(basic_paise),
                allowances_paise=int(allowances_paise),
                deductions_paise=int(deductions_paise),
            )
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="SALARY_STRUCTURE_UPDATED",
                entity_type="staff",
                entity_id=str(staff_id),
                after={
                    "basic_paise": basic_paise,
                    "allowances_paise": allowances_paise,
                    "deductions_paise": deductions_paise,
                },
            )

    def run_month(self, actor: User | None, *, month: str) -> PayrollRun:
        """Execute monthly payroll for all salaried active staff and snapshot immutable payslips."""
        authed = self._guard_payroll(actor, entity_id=month)
        clean_month = month.strip()
        if len(clean_month) != 7 or clean_month[4] != "-":
            raise ValidationError("Month must be in YYYY-MM format.", field="month")
        year, mon = int(clean_month[:4]), int(clean_month[5:7])
        _, days_in_month = calendar.monthrange(year, mon)

        with transaction(self._db_factory, self._bus) as tx:
            staff_rows = self._repo.active_staff_with_salaries(tx.conn)
            if not staff_rows:
                raise ValidationError("No active staff members have salary structures configured.")

            unpaid_map = self._repo.unpaid_leave_days_by_staff(tx.conn, clean_month)

            computed: list[tuple[object, ...]] = []
            total_gross = 0
            total_ded = 0
            total_net = 0

            for r in staff_rows:
                sid = int(r["id"])
                basic = int(r["basic_paise"])
                allow = int(r["allowances_paise"])
                fixed_ded = int(r["deductions_paise"])
                gross = basic + allow
                unpaid_days = min(unpaid_map.get(sid, 0), days_in_month)
                lop_ded = (gross * unpaid_days) // days_in_month
                net = max(0, gross - fixed_ded - lop_ded)

                total_gross += gross
                total_ded += fixed_ded + lop_ded
                total_net += net

                computed.append(
                    (
                        sid,
                        str(r["employee_code"]),
                        str(r["full_name"]),
                        str(r["department"]),
                        str(r["designation"]),
                        basic,
                        allow,
                        gross,
                        fixed_ded,
                        unpaid_days,
                        lop_ded,
                        net,
                    )
                )

            try:
                run_id, created_at = self._repo.insert_payroll_run(
                    tx.conn,
                    month=clean_month,
                    staff_count=len(computed),
                    total_gross_paise=total_gross,
                    total_deductions_paise=total_ded,
                    total_net_paise=total_net,
                    run_by_user_id=authed.id,
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError(f"Payroll for '{clean_month}' has already been finalized.") from exc

            payslip_rows = [
                (run_id, clean_month, *vals, created_at)
                for vals in computed
            ]
            self._repo.bulk_insert_payslips(tx.conn, payslip_rows)
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="PAYROLL_RUN_COMPLETED",
                entity_type="payroll_run",
                entity_id=clean_month,
                after={"staff_count": len(computed), "total_net_paise": total_net},
            )
            tx.after_commit("payroll.completed", month=clean_month, staff_count=len(computed))

        return PayrollRun(
            id=run_id,
            month=clean_month,
            staff_count=len(computed),
            total_gross_paise=total_gross,
            total_deductions_paise=total_ded,
            total_net_paise=total_net,
            created_at=created_at,
        )

    def list_payslips(self, actor: User | None, month: str) -> list[Payslip]:
        self._guard_payroll(actor, entity_id=month)
        conn = self._db_factory.open()
        try:
            return self._repo.list_payslips(conn, month)
        finally:
            conn.close()

    def get_payslip(self, actor: User | None, *, month: str, staff_id: int) -> Payslip:
        self._guard_payroll(actor, entity_id=f"{month}:{staff_id}")
        conn = self._db_factory.open()
        try:
            slip = self._repo.get_payslip(conn, month=month, staff_id=staff_id)
        finally:
            conn.close()
        if slip is None:
            raise NotFoundError(f"Payslip for staff {staff_id} in {month} not found.")
        return slip
