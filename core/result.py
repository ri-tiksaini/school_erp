"""Standardized result containers for pagination, policy checks, and bulk imports."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class PolicyResult:
    """Outcome of a password or validation policy check."""

    ok: bool
    errors: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class Page(Generic[T]):
    """Paginated query slice returned by repository and service list methods."""

    items: tuple[T, ...]
    total: int
    page: int
    page_size: int

    @property
    def total_pages(self) -> int:
        """Compute total page count so pagination bars stay accurate."""
        if self.page_size <= 0:
            return 1
        return max(1, (self.total + self.page_size - 1) // self.page_size)


@dataclass(frozen=True, slots=True)
class ImportReport:
    """Summary returned by CSV/Excel bulk import services."""

    total_rows: int
    created_count: int
    failed_count: int
    errors: tuple[str, ...] = field(default_factory=tuple)
    elapsed_seconds: float = 0.0
