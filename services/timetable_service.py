"""Timetable management service enforcing hard section, teacher, and room clash detection."""

from __future__ import annotations

from datetime import date

from core.events import EventBus
from core.exceptions import ConflictError, NotFoundError, PermissionDenied, ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.timetable_repository import TimetableRepository
from db.transaction import transaction
from models.timetable import DAY_NAMES, Substitution, TimetableSlot
from models.user import User
from security.input_sanitizer import sanitize_text
from services.audit_service import AuditService
from utils.validators import validate_iso_date


class TimetableService:
    """Enforces clash-free weekly timetables and conflict-checked daily teacher substitutions."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._tt = TimetableRepository()
        self._audit = AuditService(db_factory, bus)

    def _guard_edit(self, actor: User | None) -> User:
        try:
            require(actor, Perm.ACADEMIC_SETUP)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor, permission=Perm.ACADEMIC_SETUP, entity_type="timetable"
            )
            raise
        assert actor is not None
        return actor

    def assign_slot(
        self,
        actor: User | None,
        *,
        academic_year_id: int,
        section_id: int,
        day_of_week: int,
        period_no: int,
        subject_id: int,
        teacher_user_id: int,
        room_no: str = "",
    ) -> TimetableSlot:
        """Schedule a timetable slot while rejecting any section, teacher, or room clash."""
        authed = self._guard_edit(actor)
        if not (1 <= day_of_week <= 6):
            raise ValidationError("day_of_week must be between 1 (Mon) and 6 (Sat).")
        if not (1 <= period_no <= 12):
            raise ValidationError("period_no must be between 1 and 12.")
        clean_room = sanitize_text(room_no, max_length=32)
        day_label = DAY_NAMES[day_of_week]

        with transaction(self._db_factory, self._bus) as tx:
            sec_clash = self._tt.find_section_clash(
                tx.conn,
                academic_year_id=academic_year_id,
                section_id=section_id,
                day_of_week=day_of_week,
                period_no=period_no,
            )
            if sec_clash is not None:
                raise ConflictError(
                    f"Section clash: {sec_clash.section_label} already has {sec_clash.subject_name} on {day_label} P{period_no}."
                )

            teacher_clash = self._tt.find_teacher_clash(
                tx.conn,
                academic_year_id=academic_year_id,
                teacher_user_id=teacher_user_id,
                day_of_week=day_of_week,
                period_no=period_no,
            )
            if teacher_clash is not None:
                raise ConflictError(
                    f"Teacher clash: {teacher_clash.teacher_name} is already teaching {teacher_clash.section_label} on {day_label} P{period_no}."
                )

            room_clash = self._tt.find_room_clash(
                tx.conn,
                academic_year_id=academic_year_id,
                room_no=clean_room,
                day_of_week=day_of_week,
                period_no=period_no,
            )
            if room_clash is not None:
                raise ConflictError(
                    f"Room clash: Room '{clean_room}' is already booked by {room_clash.section_label} on {day_label} P{period_no}."
                )

            slot_id = self._tt.insert_slot(
                tx.conn,
                academic_year_id=academic_year_id,
                section_id=section_id,
                day_of_week=day_of_week,
                period_no=period_no,
                subject_id=subject_id,
                teacher_user_id=teacher_user_id,
                room_no=clean_room,
            )
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="TIMETABLE_SLOT_ASSIGNED",
                entity_type="timetable_slot",
                entity_id=str(slot_id),
                after={
                    "section_id": section_id,
                    "day_of_week": day_of_week,
                    "period_no": period_no,
                    "teacher_user_id": teacher_user_id,
                    "room_no": clean_room,
                },
            )
            slot = self._tt.get_slot(tx.conn, slot_id)
        assert slot is not None
        return slot

    def remove_slot(self, actor: User | None, slot_id: int) -> None:
        """Delete a scheduled slot and record an audit entry."""
        authed = self._guard_edit(actor)
        with transaction(self._db_factory, self._bus) as tx:
            slot = self._tt.get_slot(tx.conn, slot_id)
            if slot is None:
                raise NotFoundError(f"Timetable slot {slot_id} not found.")
            self._tt.delete_slot(tx.conn, slot_id)
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="TIMETABLE_SLOT_REMOVED",
                entity_type="timetable_slot",
                entity_id=str(slot_id),
                before={"section_label": slot.section_label, "day": slot.day_of_week, "period": slot.period_no},
            )

    def section_timetable(
        self, actor: User | None, *, academic_year_id: int, section_id: int
    ) -> list[TimetableSlot]:
        require(actor, Perm.DASHBOARD_VIEW)
        conn = self._db_factory.open()
        try:
            return self._tt.list_for_section(
                conn, academic_year_id=academic_year_id, section_id=section_id
            )
        finally:
            conn.close()

    def teacher_timetable(
        self, actor: User | None, *, academic_year_id: int, teacher_user_id: int
    ) -> list[TimetableSlot]:
        require(actor, Perm.DASHBOARD_VIEW)
        conn = self._db_factory.open()
        try:
            return self._tt.list_for_teacher(
                conn, academic_year_id=academic_year_id, teacher_user_id=teacher_user_id
            )
        finally:
            conn.close()

    def assign_substitution(
        self,
        actor: User | None,
        *,
        slot_id: int,
        sub_date: str,
        substitute_teacher_user_id: int,
        reason: str = "",
    ) -> Substitution:
        """Assign a free substitute teacher to a slot on sub_date, rejecting busy teachers."""
        authed = self._guard_edit(actor)
        clean_date = validate_iso_date(sub_date, field="sub_date", required=True)
        assert clean_date is not None
        weekday = date.fromisoformat(clean_date).isoweekday()

        with transaction(self._db_factory, self._bus) as tx:
            slot = self._tt.get_slot(tx.conn, slot_id)
            if slot is None:
                raise NotFoundError(f"Timetable slot {slot_id} not found.")
            if weekday != slot.day_of_week:
                raise ValidationError(
                    f"{clean_date} is a {DAY_NAMES.get(weekday, 'Sunday')}, not {DAY_NAMES[slot.day_of_week]}."
                )

            regular_clash = self._tt.find_teacher_clash(
                tx.conn,
                academic_year_id=slot.academic_year_id,
                teacher_user_id=substitute_teacher_user_id,
                day_of_week=slot.day_of_week,
                period_no=slot.period_no,
            )
            if regular_clash is not None:
                raise ConflictError(
                    f"Substitute teacher is already scheduled in {regular_clash.section_label} during P{slot.period_no}."
                )
            if self._tt.has_substitution_clash(
                tx.conn,
                sub_date=clean_date,
                period_no=slot.period_no,
                substitute_teacher_user_id=substitute_teacher_user_id,
            ):
                raise ConflictError(
                    f"Substitute teacher is already covering another class on {clean_date} P{slot.period_no}."
                )

            sub_id = self._tt.upsert_substitution(
                tx.conn,
                slot_id=slot_id,
                sub_date=clean_date,
                substitute_teacher_user_id=substitute_teacher_user_id,
                reason=sanitize_text(reason, max_length=200),
                created_by_user_id=authed.id,
            )
            self._audit.record_in_tx(
                tx,
                user_id=authed.id,
                action="SUBSTITUTION_ASSIGNED",
                entity_type="timetable_substitution",
                entity_id=str(sub_id),
                after={"slot_id": slot_id, "sub_date": clean_date, "substitute_teacher_user_id": substitute_teacher_user_id},
            )
            subs = [s for s in self._tt.list_substitutions_for_date(tx.conn, clean_date) if s.id == sub_id]
        return subs[0]

    def list_substitutions(self, actor: User | None, sub_date: str) -> list[Substitution]:
        require(actor, Perm.DASHBOARD_VIEW)
        clean_date = validate_iso_date(sub_date, field="sub_date", required=True)
        assert clean_date is not None
        conn = self._db_factory.open()
        try:
            return self._tt.list_substitutions_for_date(conn, clean_date)
        finally:
            conn.close()
