"""Permission-scoped FTS5 quick lookup, barcode scan path, and post-commit index sync."""

from __future__ import annotations

import re

from core.events import EventBus
from core.exceptions import PermissionDenied
from core.permissions import Perm, can, require
from db.engine import ConnectionFactory
from db.repositories.search_repository import SearchRepository
from db.transaction import transaction
from models.enums import RoleCode
from models.search import SearchHit
from models.user import User
from security.input_sanitizer import sanitize_text
from services.audit_service import AuditService

_TOKEN_RE = re.compile(r"[0-9A-Za-z]+")


def _build_fts_prefix_query(raw: str) -> str:
    """Convert raw user input into safe FTS5 prefix tokens avoiding syntax injection."""
    tokens = _TOKEN_RE.findall(raw)
    if not tokens:
        return ""
    return " AND ".join(f'"{tok}"*' for tok in tokens)


class SearchService:
    """Delivers sub-50ms ranked search, barcode scan resolution, and automatic index updates."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._repo = SearchRepository()
        self._audit = AuditService(db_factory, bus)

    def _scope_for(self, actor: User) -> tuple[list[str], list[int] | None]:
        allowed_types: list[str] = []
        if can(actor, Perm.STUDENT_VIEW):
            allowed_types.append("student")
        if can(actor, Perm.STAFF_VIEW):
            allowed_types.append("staff")

        restrict_sections: list[int] | None = None
        if actor.role_code == RoleCode.TEACHER:
            restrict_sections = list(actor.assigned_section_ids)
        return allowed_types, restrict_sections

    def _guard_quick(self, actor: User | None) -> User:
        try:
            require(actor, Perm.SEARCH_QUICK)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor, permission=Perm.SEARCH_QUICK, entity_type="search"
            )
            raise
        assert actor is not None
        return actor

    def quick(self, actor: User | None, query: str, *, limit: int = 10) -> list[SearchHit]:
        """Search students and staff by ID, name, or phone with RBAC and section scoping."""
        authed = self._guard_quick(actor)
        cleaned = sanitize_text(query, max_length=100)
        fts_query = _build_fts_prefix_query(cleaned)
        if not fts_query:
            return []

        allowed_types, restrict_sections = self._scope_for(authed)
        conn = self._db_factory.open()
        try:
            return self._repo.quick_search(
                conn,
                fts_query=fts_query,
                allowed_entity_types=allowed_types,
                restrict_student_sections=restrict_sections,
                limit=limit,
            )
        finally:
            conn.close()

    def exact(self, actor: User | None, identifier: str) -> SearchHit | None:
        """Resolve an exact admission number or employee code (USB barcode scanner path)."""
        authed = self._guard_quick(actor)
        cleaned = sanitize_text(identifier, max_length=64)
        if not cleaned:
            return None

        allowed_types, restrict_sections = self._scope_for(authed)
        conn = self._db_factory.open()
        try:
            return self._repo.exact_lookup(
                conn,
                identifier=cleaned,
                allowed_entity_types=allowed_types,
                restrict_student_sections=restrict_sections,
            )
        finally:
            conn.close()

    def reindex(self) -> int:
        """Rebuild the FTS5 index atomically from active database tables."""
        with transaction(self._db_factory) as tx:
            return self._repo.rebuild_all(tx.conn)

    def set_student_section(self, student_id: int, section_id: int | None) -> None:
        """Update section_id on an indexed student so teacher scoping stays accurate."""
        with transaction(self._db_factory) as tx:
            self._repo.update_student_section(
                tx.conn, student_id=student_id, section_id=section_id
            )

    def remember(self, actor: User | None, hit: SearchHit) -> None:
        """Save a viewed hit to the user's recent lookup list."""
        authed = self._guard_quick(actor)
        with transaction(self._db_factory) as tx:
            self._repo.remember_recent(tx.conn, user_id=authed.id, hit=hit)

    def recent(self, actor: User | None, *, limit: int = 20) -> list[SearchHit]:
        """Return the user's recently viewed students and staff."""
        authed = self._guard_quick(actor)
        conn = self._db_factory.open()
        try:
            return self._repo.list_recent(conn, user_id=authed.id, limit=limit)
        finally:
            conn.close()

    def attach_event_listeners(self, bus: EventBus) -> None:
        """Keep search_index automatically synchronized on post-commit domain events."""
        bus.on("student.created", self._on_student_changed)
        bus.on("student.updated", self._on_student_changed)
        bus.on("student.deactivated", self._on_student_changed)
        bus.on("student.bulk_imported", self._on_bulk_imported)
        bus.on("staff.created", self._on_staff_changed)
        bus.on("enrollment.changed", self._on_enrollment_changed)

    def _on_student_changed(self, student_id: int, **_kwargs: object) -> None:
        with transaction(self._db_factory) as tx:
            self._repo.index_student(tx.conn, student_id)

    def _on_staff_changed(self, staff_id: int, **_kwargs: object) -> None:
        with transaction(self._db_factory) as tx:
            self._repo.index_staff(tx.conn, staff_id)

    def _on_enrollment_changed(self, student_id: int, section_id: int | None = None, **_kwargs: object) -> None:
        self.set_student_section(student_id, section_id)

    def _on_bulk_imported(self, **_kwargs: object) -> None:
        self.reindex()
