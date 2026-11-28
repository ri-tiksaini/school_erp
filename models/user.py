"""User and role dataclasses passed between repositories, services, and UI."""

from __future__ import annotations

from dataclasses import dataclass, field

from models.enums import RoleCode


@dataclass(frozen=True, slots=True)
class Role:
    """Represents a named RBAC role stored in the roles table."""

    id: int
    code: RoleCode
    name: str
    description: str = ""


@dataclass(frozen=True, slots=True)
class User:
    """Authenticated or managed user record (never exposes password_hash to UI)."""

    id: int
    username: str
    full_name: str
    role_id: int
    role_code: RoleCode
    role_name: str
    is_active: bool = True
    must_change_password: bool = False
    failed_login_count: int = 0
    locked_until: str | None = None
    last_login_at: str | None = None
    created_at: str = ""
    updated_at: str = ""
    assigned_section_ids: tuple[int, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class UserCreate:
    """Validated input payload for creating a new user account."""

    username: str
    full_name: str
    password: str
    role_code: RoleCode
    must_change_password: bool = True


@dataclass(frozen=True, slots=True)
class UserUpdate:
    """Partial update payload for modifying an existing user account."""

    full_name: str | None = None
    role_code: RoleCode | None = None
    is_active: bool | None = None
    must_change_password: bool | None = None
