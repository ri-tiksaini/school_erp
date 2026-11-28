"""Typed domain exceptions caught centrally by the UI message bar."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base domain error separating user-facing failures from unexpected crashes."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ValidationError(AppError):
    """Raised when user input or domain invariants fail validation."""

    def __init__(
        self,
        message: str,
        *,
        field: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.field = field


class PermissionDenied(AppError):
    """Raised when the current user lacks the required permission or scope."""


class NotFoundError(AppError):
    """Raised when a requested record does not exist or is soft-deleted."""


class ConflictError(AppError):
    """Raised on uniqueness violations, clashes, or state transition conflicts."""
