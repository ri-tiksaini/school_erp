"""SQLite repository for notices, acknowledgements, calendar events, health records, and outbox."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso
from models.notice import CalendarEvent, HealthRecord, Notice, OutboxMessage


class NoticeRepository:
    def insert_notice(
        self,
        conn: sqlite3.Connection,
        *,
        title: str,
        body: str,
        audience: str,
        user_id: int,
        expires_on: str | None,
    ) -> int:
        cur = conn.execute(
            """
            INSERT INTO notices (title, body, audience, published_by_user_id, published_at, expires_on)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (title, body, audience, user_id, utc_now_iso(), expires_on),
        )
        return int(cur.lastrowid)

    def acknowledge(self, conn: sqlite3.Connection, *, notice_id: int, user_id: int) -> None:
        conn.execute(
            """
            INSERT INTO notice_acknowledgements (notice_id, user_id, acknowledged_at)
            VALUES (?, ?, ?)
            ON CONFLICT(notice_id, user_id) DO NOTHING;
            """,
            (notice_id, user_id, utc_now_iso()),
        )

    def list_notices(self, conn: sqlite3.Connection) -> list[Notice]:
        rows = conn.execute(
            """
            SELECT n.*,
                   (SELECT COUNT(*) FROM notice_acknowledgements na WHERE na.notice_id = n.id) AS ack_count
            FROM notices n
            WHERE n.deleted_at IS NULL
            ORDER BY n.id DESC;
            """
        ).fetchall()
        return [
            Notice(
                id=int(r["id"]),
                title=str(r["title"]),
                body=str(r["body"]),
                audience=str(r["audience"]),
                published_by_user_id=int(r["published_by_user_id"]),
                published_at=str(r["published_at"]),
                expires_on=r["expires_on"],
                ack_count=int(r["ack_count"]),
            )
            for r in rows
        ]

    def insert_outbox(
        self,
        conn: sqlite3.Connection,
        *,
        recipient: str,
        channel: str,
        subject: str,
        body: str,
        user_id: int,
    ) -> int:
        cur = conn.execute(
            """
            INSERT INTO message_outbox (recipient, channel, subject, body, status, created_by_user_id, created_at)
            VALUES (?, ?, ?, ?, 'QUEUED', ?, ?);
            """,
            (recipient, channel, subject, body, user_id, utc_now_iso()),
        )
        return int(cur.lastrowid)

    def list_outbox(self, conn: sqlite3.Connection) -> list[OutboxMessage]:
        rows = conn.execute("SELECT * FROM message_outbox ORDER BY id DESC;").fetchall()
        return [
            OutboxMessage(
                id=int(r["id"]),
                recipient=str(r["recipient"]),
                channel=str(r["channel"]),
                subject=str(r["subject"]),
                body=str(r["body"]),
                status=str(r["status"]),
                created_at=str(r["created_at"]),
            )
            for r in rows
        ]

    def insert_event(
        self,
        conn: sqlite3.Connection,
        *,
        academic_year_id: int,
        title: str,
        event_type: str,
        start_date: str,
        end_date: str,
        description: str,
        user_id: int,
    ) -> int:
        cur = conn.execute(
            """
            INSERT INTO calendar_events (
                academic_year_id, title, event_type, start_date, end_date,
                description, created_by_user_id, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (academic_year_id, title, event_type, start_date, end_date, description, user_id, utc_now_iso()),
        )
        return int(cur.lastrowid)

    def list_events(self, conn: sqlite3.Connection, academic_year_id: int) -> list[CalendarEvent]:
        rows = conn.execute(
            "SELECT * FROM calendar_events WHERE academic_year_id = ? ORDER BY start_date ASC;",
            (academic_year_id,),
        ).fetchall()
        return [
            CalendarEvent(
                id=int(r["id"]),
                academic_year_id=int(r["academic_year_id"]),
                title=str(r["title"]),
                event_type=str(r["event_type"]),
                start_date=str(r["start_date"]),
                end_date=str(r["end_date"]),
                description=str(r["description"]),
            )
            for r in rows
        ]

    def insert_health_record(
        self,
        conn: sqlite3.Connection,
        *,
        student_id: int,
        record_date: str,
        record_type: str,
        summary_encrypted: str,
        user_id: int,
    ) -> int:
        cur = conn.execute(
            """
            INSERT INTO health_records (
                student_id, record_date, record_type, summary_encrypted, recorded_by_user_id, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (student_id, record_date, record_type, summary_encrypted, user_id, utc_now_iso()),
        )
        return int(cur.lastrowid)

    def list_health_records(self, conn: sqlite3.Connection, student_id: int) -> list[HealthRecord]:
        rows = conn.execute(
            "SELECT * FROM health_records WHERE student_id = ? ORDER BY record_date DESC, id DESC;",
            (student_id,),
        ).fetchall()
        return [
            HealthRecord(
                id=int(r["id"]),
                student_id=int(r["student_id"]),
                record_date=str(r["record_date"]),
                record_type=str(r["record_type"]),
                summary=str(r["summary_encrypted"]),
                created_at=str(r["created_at"]),
            )
            for r in rows
        ]
    def delete_notice(self, conn: sqlite3.Connection, notice_id: int) -> bool:
        conn.execute("DELETE FROM notice_acknowledgements WHERE notice_id = ?;", (notice_id,))
        cur = conn.execute("DELETE FROM notices WHERE id = ?;", (notice_id,))
        return cur.rowcount > 0

    def delete_event(self, conn: sqlite3.Connection, event_id: int) -> bool:
        cur = conn.execute("DELETE FROM calendar_events WHERE id = ?;", (event_id,))
        return cur.rowcount > 0

    def list_all_health_records(self, conn: sqlite3.Connection) -> list[dict[str, object]]:
        rows = conn.execute(
            """
            SELECT h.id, h.student_id, h.record_type, h.summary_encrypted, h.record_date,
                   s.admission_no, s.first_name || ' ' || s.last_name AS student_name
            FROM health_records h
            JOIN students s ON s.id = h.student_id
            ORDER BY h.record_date DESC, h.id DESC;
            """
        ).fetchall()
        return [dict(r) for r in rows]

    def delete_health_record(self, conn: sqlite3.Connection, record_id: int) -> bool:
        cur = conn.execute("DELETE FROM health_records WHERE id = ?;", (record_id,))
        return cur.rowcount > 0
