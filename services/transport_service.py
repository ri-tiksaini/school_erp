"""Bus route management and capacity-enforced student transport assignment service."""

from __future__ import annotations

from datetime import date
import sqlite3

from core.events import EventBus
from core.exceptions import ConflictError, NotFoundError, PermissionDenied, ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.transport_repository import TransportRepository
from db.transaction import transaction
from models.transport import BusRoute, BusStop
from models.user import User
from security.input_sanitizer import sanitize_text
from services.audit_service import AuditService


class TransportService:
    """Enforces strict bus seating capacity limits when assigning students to routes."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._repo = TransportRepository()
        self._audit = AuditService(db_factory, bus)

    def _guard(self, actor: User | None) -> User:
        try:
            require(actor, Perm.TRANSPORT_MANAGE)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor, permission=Perm.TRANSPORT_MANAGE, entity_type="transport"
            )
            raise
        assert actor is not None
        return actor

    def create_route(
        self,
        actor: User | None,
        *,
        route_code: str,
        name: str,
        capacity: int,
        vehicle_no: str = "",
        driver_name: str = "",
        driver_phone: str = "",
        monthly_fee_paise: int = 0,
    ) -> BusRoute:
        authed = self._guard(actor)
        code = sanitize_text(route_code, max_length=24).upper()
        clean_name = sanitize_text(name, max_length=100)
        if not code or not clean_name or capacity <= 0:
            raise ValidationError("Route code, name, and positive capacity are required.")
        with transaction(self._db_factory, self._bus) as tx:
            try:
                route_id = self._repo.insert_route(
                    tx.conn,
                    route_code=code,
                    name=clean_name,
                    vehicle_no=sanitize_text(vehicle_no, max_length=32),
                    driver_name=sanitize_text(driver_name, max_length=80),
                    driver_phone=sanitize_text(driver_phone, max_length=24),
                    capacity=int(capacity),
                    monthly_fee_paise=int(monthly_fee_paise),
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError(f"Route code '{code}' already exists.") from exc
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="BUS_ROUTE_CREATED",
                entity_type="transport_route",
                entity_id=str(route_id),
                after={"route_code": code, "capacity": capacity},
            )
            route = self._repo.get_route(tx.conn, route_id)
        assert route is not None
        return route

    def add_stop(
        self, actor: User | None, *, route_id: int, stop_name: str, stop_order: int = 1, pickup_time: str = ""
    ) -> BusStop:
        self._guard(actor)
        with transaction(self._db_factory, self._bus) as tx:
            return self._repo.insert_stop(
                tx.conn,
                route_id=route_id,
                stop_name=sanitize_text(stop_name, max_length=100),
                stop_order=int(stop_order),
                pickup_time=sanitize_text(pickup_time, max_length=16),
            )

    def assign_student(
        self,
        actor: User | None,
        *,
        academic_year_id: int,
        student_id: int,
        route_id: int,
        stop_id: int | None = None,
    ) -> int:
        """Assign a student to a bus route atomically, rejecting if capacity is full."""
        authed = self._guard(actor)
        with transaction(self._db_factory, self._bus) as tx:
            route = self._repo.get_route(tx.conn, route_id)
            if route is None:
                raise NotFoundError(f"Bus route {route_id} not found.")
            current_load = self._repo.count_assigned(
                tx.conn, academic_year_id=academic_year_id, route_id=route_id
            )
            if current_load >= route.capacity:
                raise ConflictError(
                    f"Bus route '{route.route_code}' is at full capacity ({current_load}/{route.capacity})."
                )
            try:
                assign_id = self._repo.insert_assignment(
                    tx.conn,
                    academic_year_id=academic_year_id,
                    student_id=student_id,
                    route_id=route_id,
                    stop_id=stop_id,
                    assigned_on=date.today().isoformat(),
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError("Student is already assigned to a transport route this year.") from exc
            return assign_id

    def list_routes(self, actor: User | None, *, academic_year_id: int | None = None) -> list[BusRoute]:
        self._guard(actor)
        conn = self._db_factory.open()
        try:
            return self._repo.list_routes(conn, academic_year_id=academic_year_id)
        finally:
            conn.close()
    def delete_route(self, actor: User | None, route_id: int) -> None:
        require(actor, Perm.TRANSPORT_MANAGE)
        try:
            with transaction(self._db_factory, self._bus) as tx:
                if not self._repo.delete_route(tx.conn, route_id):
                    raise ValidationError("Bus route not found.")
                self._audit.record_in_tx(
                    tx,
                    user_id=actor.id if actor else None,
                    action="TRANSPORT_ROUTE_DELETED",
                    entity_type="transport_route",
                    entity_id=str(route_id),
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError("Cannot delete bus route while students are assigned to it.") from exc
