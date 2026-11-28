"""SQLite FTS5 repository for sub-50ms permission-scoped search and recent lookups."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso
from models.search import SearchHit


class SearchRepository:
    """Manages the FTS5 search_index virtual table and recent_lookups table."""

    def upsert_entry(
        self,
        conn: sqlite3.Connection,
        *,
        entity_type: str,
        entity_id: int,
        section_id: int | None,
        identifier: str,
        title: str,
        subtitle: str,
        search_text: str,
    ) -> None:
        """Replace a single entity's row inside the FTS5 search_index."""
        conn.execute(
            "DELETE FROM search_index WHERE entity_type = ? AND entity_id = ?;",
            (entity_type, entity_id),
        )
        conn.execute(
            """
            INSERT INTO search_index (
                entity_type, entity_id, section_id, identifier, title, subtitle, search_text
            )
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (entity_type, entity_id, section_id, identifier, title, subtitle, search_text),
        )

    def delete_entry(self, conn: sqlite3.Connection, *, entity_type: str, entity_id: int) -> None:
        """Remove a deactivated or deleted entity from search_index."""
        conn.execute(
            "DELETE FROM search_index WHERE entity_type = ? AND entity_id = ?;",
            (entity_type, entity_id),
        )

    def rebuild_all(self, conn: sqlite3.Connection) -> int:
        """Rebuild the entire FTS5 search_index from active students and staff in bulk."""
        conn.execute("DELETE FROM search_index;")

        conn.execute(
            """
            INSERT INTO search_index (
                entity_type, entity_id, section_id, identifier, title, subtitle, search_text
            )
            SELECT
                'student',
                s.id,
                NULL,
                s.admission_no,
                s.full_name,
                TRIM(COALESCE(s.phone, '') || CASE WHEN s.status != 'ACTIVE' THEN ' [' || s.status || ']' ELSE '' END),
                s.admission_no || ' ' || s.full_name || ' ' || COALESCE(s.phone, '') || ' ' || COALESCE(s.email, '')
            FROM students s
            WHERE s.deleted_at IS NULL;
            """
        )

        conn.execute(
            """
            INSERT INTO search_index (
                entity_type, entity_id, section_id, identifier, title, subtitle, search_text
            )
            SELECT
                'staff',
                st.id,
                NULL,
                st.employee_code,
                st.full_name,
                TRIM(st.department || CASE WHEN st.designation != '' THEN ' — ' || st.designation ELSE '' END),
                st.employee_code || ' ' || st.full_name || ' ' || st.department || ' ' || COALESCE(st.phone, '')
            FROM staff st
            WHERE st.deleted_at IS NULL AND st.is_active = 1;
            """
        )

        row = conn.execute("SELECT COUNT(*) AS cnt FROM search_index;").fetchone()
        return int(row["cnt"])

    def index_student(self, conn: sqlite3.Connection, student_id: int) -> None:
        """Synchronize one student's row in search_index after a create or update."""
        row = conn.execute(
            """
            SELECT id, admission_no, full_name, phone, email, status, deleted_at
            FROM students WHERE id = ?;
            """,
            (student_id,),
        ).fetchone()
        if row is None or row["deleted_at"] is not None:
            self.delete_entry(conn, entity_type="student", entity_id=student_id)
            return
        subtitle = str(row["phone"] or "")
        if row["status"] != "ACTIVE":
            subtitle = f"{subtitle} [{row['status']}]".strip()
        self.upsert_entry(
            conn,
            entity_type="student",
            entity_id=int(row["id"]),
            section_id=None,
            identifier=str(row["admission_no"]),
            title=str(row["full_name"]),
            subtitle=subtitle,
            search_text=f"{row['admission_no']} {row['full_name']} {row['phone'] or ''} {row['email'] or ''}",
        )

    def index_staff(self, conn: sqlite3.Connection, staff_id: int) -> None:
        """Synchronize one staff member's row in search_index after a create or update."""
        row = conn.execute(
            """
            SELECT id, employee_code, full_name, department, designation, phone, is_active, deleted_at
            FROM staff WHERE id = ?;
            """,
            (staff_id,),
        ).fetchone()
        if row is None or row["deleted_at"] is not None or not row["is_active"]:
            self.delete_entry(conn, entity_type="staff", entity_id=staff_id)
            return
        subtitle = str(row["department"])
        if row["designation"]:
            subtitle = f"{subtitle} — {row['designation']}"
        self.upsert_entry(
            conn,
            entity_type="staff",
            entity_id=int(row["id"]),
            section_id=None,
            identifier=str(row["employee_code"]),
            title=str(row["full_name"]),
            subtitle=subtitle,
            search_text=f"{row['employee_code']} {row['full_name']} {row['department']} {row['phone'] or ''}",
        )

    def update_student_section(
        self, conn: sqlite3.Connection, *, student_id: int, section_id: int | None
    ) -> None:
        """Update section_id metadata on an indexed student for teacher row-level scoping."""
        row = conn.execute(
            """
            SELECT identifier, title, subtitle, search_text
            FROM search_index
            WHERE entity_type = 'student' AND entity_id = ?;
            """,
            (student_id,),
        ).fetchone()
        if row is None:
            return
        self.upsert_entry(
            conn,
            entity_type="student",
            entity_id=student_id,
            section_id=section_id,
            identifier=str(row["identifier"]),
            title=str(row["title"]),
            subtitle=str(row["subtitle"]),
            search_text=str(row["search_text"]),
        )

    def quick_search(
        self,
        conn: sqlite3.Connection,
        *,
        fts_query: str,
        allowed_entity_types: list[str],
        restrict_student_sections: list[int] | None = None,
        limit: int = 10,
    ) -> list[SearchHit]:
        """Run a ranked FTS5 MATCH query filtered by RBAC entity types and teacher sections."""
        if not allowed_entity_types:
            return []

        clauses = ["search_index MATCH ?"]
        params: list[object] = [fts_query]

        type_placeholders = ", ".join("?" for _ in allowed_entity_types)
        clauses.append(f"entity_type IN ({type_placeholders})")
        params.extend(allowed_entity_types)

        if restrict_student_sections is not None:
            if not restrict_student_sections:
                clauses.append("entity_type != 'student'")
            else:
                sec_ph = ", ".join("?" for _ in restrict_student_sections)
                clauses.append(
                    f"(entity_type != 'student' OR section_id IN ({sec_ph}))"
                )
                params.extend(restrict_student_sections)

        where_sql = " AND ".join(clauses)
        params.append(int(limit))

        rows = conn.execute(
            f"""
            SELECT
                entity_type,
                entity_id,
                section_id,
                identifier,
                title,
                subtitle,
                bm25(search_index, 0.0, 0.0, 0.0, 10.0, 5.0, 2.0, 1.0) AS rank
            FROM search_index
            WHERE {where_sql}
            ORDER BY rank ASC
            LIMIT ?;
            """,
            params,
        ).fetchall()
        return [
            SearchHit(
                entity_type=str(r["entity_type"]),
                entity_id=int(r["entity_id"]),
                section_id=int(r["section_id"]) if r["section_id"] is not None else None,
                identifier=str(r["identifier"]),
                title=str(r["title"]),
                subtitle=str(r["subtitle"]),
                rank=float(r["rank"]),
            )
            for r in rows
        ]

    def exact_lookup(
        self,
        conn: sqlite3.Connection,
        *,
        identifier: str,
        allowed_entity_types: list[str],
        restrict_student_sections: list[int] | None = None,
    ) -> SearchHit | None:
        """Fast exact-identifier lookup for USB barcode/ID-card scanners."""
        if not allowed_entity_types:
            return None

        clauses = ["LOWER(identifier) = LOWER(?)"]
        params: list[object] = [identifier]

        type_placeholders = ", ".join("?" for _ in allowed_entity_types)
        clauses.append(f"entity_type IN ({type_placeholders})")
        params.extend(allowed_entity_types)

        if restrict_student_sections is not None:
            if not restrict_student_sections:
                clauses.append("entity_type != 'student'")
            else:
                sec_ph = ", ".join("?" for _ in restrict_student_sections)
                clauses.append(
                    f"(entity_type != 'student' OR section_id IN ({sec_ph}))"
                )
                params.extend(restrict_student_sections)

        row = conn.execute(
            f"""
            SELECT entity_type, entity_id, section_id, identifier, title, subtitle
            FROM search_index
            WHERE {' AND '.join(clauses)}
            LIMIT 1;
            """,
            params,
        ).fetchone()
        if row is None:
            return None
        return SearchHit(
            entity_type=str(row["entity_type"]),
            entity_id=int(row["entity_id"]),
            section_id=int(row["section_id"]) if row["section_id"] is not None else None,
            identifier=str(row["identifier"]),
            title=str(row["title"]),
            subtitle=str(row["subtitle"]),
            rank=0.0,
        )

    def remember_recent(self, conn: sqlite3.Connection, *, user_id: int, hit: SearchHit) -> None:
        """Record or bump a recently opened entity for a user."""
        conn.execute(
            """
            INSERT INTO recent_lookups (
                user_id, entity_type, entity_id, identifier, title, subtitle, viewed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, entity_type, entity_id)
            DO UPDATE SET
                identifier = excluded.identifier,
                title = excluded.title,
                subtitle = excluded.subtitle,
                viewed_at = excluded.viewed_at;
            """,
            (
                user_id,
                hit.entity_type,
                hit.entity_id,
                hit.identifier,
                hit.title,
                hit.subtitle,
                utc_now_iso(),
            ),
        )

    def list_recent(self, conn: sqlite3.Connection, *, user_id: int, limit: int = 20) -> list[SearchHit]:
        """Return the user's most recently viewed items."""
        rows = conn.execute(
            """
            SELECT entity_type, entity_id, identifier, title, subtitle
            FROM recent_lookups
            WHERE user_id = ?
            ORDER BY viewed_at DESC, id DESC
            LIMIT ?;
            """,
            (user_id, int(limit)),
        ).fetchall()
        return [
            SearchHit(
                entity_type=str(r["entity_type"]),
                entity_id=int(r["entity_id"]),
                identifier=str(r["identifier"]),
                title=str(r["title"]),
                subtitle=str(r["subtitle"]),
            )
            for r in rows
        ]
