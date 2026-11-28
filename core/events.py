"""In-process publish/subscribe bus to keep modules decoupled."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
import logging
from typing import Any

EventHandler = Callable[..., None]
_logger = logging.getLogger(__name__)


class EventBus:
    """Lightweight synchronous event dispatcher triggered strictly post-commit."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[EventHandler]] = defaultdict(list)

    def on(self, event_name: str, handler: EventHandler) -> None:
        """Subscribe a handler to an event name without duplicating registrations."""
        if handler not in self._handlers[event_name]:
            self._handlers[event_name].append(handler)

    def off(self, event_name: str, handler: EventHandler) -> None:
        """Unsubscribe a previously registered handler when a view closes."""
        handlers = self._handlers.get(event_name)
        if handlers and handler in handlers:
            handlers.remove(handler)

    def emit(self, event_name: str, **payload: Any) -> None:
        """Notify all current subscribers for an event name with keyword payload."""
        for handler in list(self._handlers.get(event_name, ())):
            try:
                handler(**payload)
            except Exception:
                _logger.exception("Event handler failed for '%s'", event_name)
                raise
