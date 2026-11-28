"""Core domain primitives: context, typed exceptions, and event bus."""

from core.context import AppContext
from core.events import EventBus
from core.exceptions import (
    AppError,
    ConflictError,
    NotFoundError,
    PermissionDenied,
    ValidationError,
)

__all__ = [
    "AppContext",
    "EventBus",
    "AppError",
    "ValidationError",
    "PermissionDenied",
    "NotFoundError",
    "ConflictError",
]
