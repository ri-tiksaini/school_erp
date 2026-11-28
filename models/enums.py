"""Canonical domain enumerations shared across layers."""

from __future__ import annotations

from enum import StrEnum


class RoleCode(StrEnum):
    """Fixed role identifiers mapped to permissions in core/permission_matrix.py."""

    ADMIN = "ADMIN"
    PRINCIPAL = "PRINCIPAL"
    ACCOUNTANT = "ACCOUNTANT"
    TEACHER = "TEACHER"
    LIBRARIAN = "LIBRARIAN"
    CLERK = "CLERK"
