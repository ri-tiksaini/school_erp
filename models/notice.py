"""Notice board, academic calendar, encrypted health record, and offline outbox dataclasses."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Notice:
    id: int
    title: str
    body: str
    audience: str
    published_by_user_id: int
    published_at: str
    expires_on: str | None = None
    ack_count: int = 0


@dataclass(frozen=True, slots=True)
class CalendarEvent:
    id: int
    academic_year_id: int
    title: str
    event_type: str
    start_date: str
    end_date: str
    description: str = ""


@dataclass(frozen=True, slots=True)
class HealthRecord:
    id: int
    student_id: int
    record_date: str
    record_type: str
    summary: str
    created_at: str


@dataclass(frozen=True, slots=True)
class OutboxMessage:
    id: int
    recipient: str
    channel: str
    subject: str
    body: str
    status: str
    created_at: str
