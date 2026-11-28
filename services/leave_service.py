"""Staff leave application and approval workflow service."""

from __future__ import annotations

from datetime import date

from core.events import EventBus
from core.exceptions import ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.payroll_repository import PayrollRepository
from db.transaction import transaction
from models.payroll import LeaveRequest
from models.user import User
from security.input_sanitizer import sanitize_text
from services.audit_service import AuditService
from utils.validators import validate_iso_date


class LeaveService:
    """Manages staff leave applications (CL/SL/EL/LWP) and approval decisions."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._repo = PayrollRepository()
        self._audit = AuditService(db_factory, bus)

    def apply_leave(
        self,
        actor: User | None,
        *,
        staff_id: int,
        leave_type: str,
        start_date: str,
        end_date: str,
        reason: str = "",
    ) -> int:
        require(actor, Perm.STAFF_VIEW)
        assert actor is not None
        lt = leave_type.strip().upper()
        if lt not in ("CL", "SL", "EL", "LWP"):
            raise ValidationError("Leave type must be CL, SL, EL, or LWP.")
        s_date = validate_iso_date(start_date, field="start_date", required=True)
        e_date = validate_iso_date(end_date, field="end_date", required=True)
        assert s_date is not None and e_date is not None
        days = (date.fromisoformat(e_date) - date.fromisoformat(s_date)).days + 1
        if days <= 0:
            raise ValidationError("End date must be on or after start date.")
        is_paid = lt != "LWP"

        with transaction(self._db_factory, self._bus) as tx:
            req_id = self._repo.insert_leave(
                tx.conn,
                staff_id=staff_id,
                leave_type=lt,
                start_date=s_date,
                end_date=e_date,
                days_count=days,
                is_paid=is_paid,
                reason=sanitize_text(reason, max_length=250),
            )
            self._audit.record_in_tx(
                tx,
                user_id=actor.id,
                action="LEAVE_APPLIED",
                entity_type="leave_request",
                entity_id=str(req_id),
                after={"staff_id": staff_id, "leave_type": lt, "days": days},
            )
            return req_id

    def decide_leave(self, actor: User | None, *, request_id: int, approve: bool) -> None:
        require(actor, Perm.STAFF_MANAGE)
        assert actor is not None
        status = "APPROVED" if approve else "REJECTED"
        with transaction(self._db_factory, self._bus) as tx:
            self._repo.decide_leave(
                tx.conn, request_id=request_id, status=status, reviewer_user_id=actor.id
            )
            self._audit.record_in_tx(
                tx,
                user_id=actor.id,
                action=f"LEAVE_{status}",
                entity_type="leave_request",
                entity_id=str(request_id),
            )

    def list_requests(self, actor: User | None) -> list[LeaveRequest]:
        require(actor, Perm.STAFF_VIEW)
        conn = self._db_factory.open()
        try:
            return self._repo.list_leaves(conn)
        finally:
            conn.close()
    def delete_request(self, actor: User | None, leave_id: int) -> None:
        require(actor, Perm.STAFF_MANAGE)
        with transaction(self._db_factory, self._bus) as tx:
            if not self._repo.delete_leave(tx.conn, leave_id):
                raise ValidationError("Leave request not found.")
            self._audit.record_in_tx(
                tx,
                user_id=actor.id if actor else None,
                action="LEAVE_DELETED",
                entity_type="leave_request",
                entity_id=str(leave_id),
            )
