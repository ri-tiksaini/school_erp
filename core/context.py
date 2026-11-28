"""Single dependency container passed down to avoid global mutable state."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from config.settings import AppConfig
from core.events import EventBus

if TYPE_CHECKING:
    from db.engine import ConnectionFactory


@dataclass(slots=True)
class AppContext:
    """Holds config, thread-safe DB factory (local or remote LAN), event bus, session, and LAN manager."""

    config: AppConfig
    db_factory: ConnectionFactory
    bus: EventBus
    session: Any | None = None
    local_db_factory: ConnectionFactory | None = None
    lan_manager: Any | None = None
    remote_server_url: str | None = None

    def __post_init__(self) -> None:
        if self.local_db_factory is None:
            self.local_db_factory = self.db_factory
