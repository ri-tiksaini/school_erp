"""Role-based masking for sensitive personal, medical, and banking fields."""

from __future__ import annotations

from models.enums import RoleCode
from models.user import User


def mask_sensitive(value: str | None, *, actor: User | None, allowed_roles: set[RoleCode]) -> str:
    """Mask sensitive text unless the viewer belongs to an authorized role."""
    if not value:
        return "—"
    if actor is not None and actor.role_code in allowed_roles:
        return value
    if len(value) <= 4:
        return "****"
    return "****" + value[-4:]
