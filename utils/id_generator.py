"""Pure formatting helpers for gap-free admission, employee, and receipt numbers."""

from __future__ import annotations


def format_admission_no(year: int, seq: int) -> str:
    """Format a student admission number like 2026-0001."""
    return f"{year}-{seq:04d}"


def format_employee_code(department: str, year: int, seq: int) -> str:
    """Format a staff employee code like TCH-2026-0001."""
    prefix = "".join(ch for ch in department.upper() if ch.isalpha())[:3] or "STF"
    return f"{prefix}-{year}-{seq:04d}"


def format_receipt_no(fiscal_year: str, seq: int) -> str:
    """Format a fee receipt number like RCPT/2026-27/000123."""
    return f"RCPT/{fiscal_year}/{seq:06d}"
