"""In-memory desktop session tracking active user and idle timeout."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from core.permissions import can
from models.user import User


class Session:
    """Tracks the logged-in user and enforces configurable idle auto-lock."""

    def __init__(self, *, idle_timeout_minutes: int = 30) -> None:
        self._user: User | None = None
        self._idle_timeout = timedelta(minutes=max(1, idle_timeout_minutes))
        self._last_activity: datetime | None = None

    def set_user(self, user: User) -> None:
        """Start an authenticated session and initialize the idle clock."""
        self._user = user
        self.touch()

    def clear(self) -> None:
        """End the current session on logout or idle lock."""
        self._user = None
        self._last_activity = None

    def current_user(self) -> User | None:
        """Return the active user, or None if logged out or expired."""
        if self._user is None or self.is_expired():
            return None
        return self._user

    def touch(self, now: datetime | None = None) -> None:
        """Reset the idle timer on user interaction."""
        if self._user is not None:
            self._last_activity = now or datetime.now(timezone.utc)

    def is_expired(self, now: datetime | None = None) -> bool:
        """Return True when the session has exceeded its configured idle timeout."""
        if self._user is None or self._last_activity is None:
            return True
        current = now or datetime.now(timezone.utc)
        return (current - self._last_activity) >= self._idle_timeout

    def has(self, perm: str) -> bool:
        """Convenience RBAC check against the currently active session user."""
        return can(self.current_user(), perm)
