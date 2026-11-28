"""Reusable input validation helpers for dates, phones, emails, and names."""

from __future__ import annotations

from datetime import date
import re

from core.exceptions import ValidationError

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_RE = re.compile(r"^[0-9+\-\s()]{7,20}$")


def validate_iso_date(value: str | None, *, field: str = "date", required: bool = False) -> str | None:
    """Ensure a date string is valid ISO-8601 YYYY-MM-DD."""
    if value is None or not value.strip():
        if required:
            raise ValidationError(f"{field} is required (YYYY-MM-DD).", field=field)
        return None
    cleaned = value.strip()
    try:
        date.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValidationError(
            f"Invalid {field} '{cleaned}'; expected YYYY-MM-DD.", field=field
        ) from exc
    return cleaned


def validate_phone(value: str | None, *, field: str = "phone", required: bool = False) -> str:
    """Validate phone string format while allowing country codes and spaces."""
    cleaned = (value or "").strip()
    if not cleaned:
        if required:
            raise ValidationError(f"{field} is required.", field=field)
        return ""
    if not _PHONE_RE.match(cleaned):
        raise ValidationError(f"Invalid {field}: {cleaned!r}", field=field)
    return cleaned


def validate_email(value: str | None, *, field: str = "email") -> str:
    """Validate optional email address syntax."""
    cleaned = (value or "").strip()
    if not cleaned:
        return ""
    if not _EMAIL_RE.match(cleaned):
        raise ValidationError(f"Invalid {field}: {cleaned!r}", field=field)
    return cleaned
