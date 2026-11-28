"""Export permission gate and watermark metadata generator."""

from __future__ import annotations

from datetime import datetime, timezone

from core.permissions import Perm, require
from models.user import User


def authorize_export(actor: User | None) -> tuple[User, str]:
    """Enforce Perm.DATA_EXPORT and return (actor, watermark_string)."""
    require(actor, Perm.DATA_EXPORT)
    assert actor is not None
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return actor, f"Exported by {actor.username} at {ts}"
