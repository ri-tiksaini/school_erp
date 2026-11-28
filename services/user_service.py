"""RBAC-guarded user administration service with audited writes and denial logging."""

from __future__ import annotations

import sqlite3

from core.events import EventBus
from core.exceptions import ConflictError, NotFoundError, PermissionDenied, ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.user_repository import UserRepository
from db.transaction import transaction
from models.enums import RoleCode
from models.user import Role, User, UserCreate
from security.input_sanitizer import sanitize_text
from security.password_policy import check_policy, hash_password
from services.audit_service import AuditService


class UserService:
    """Manages user accounts and role assignments strictly under Perm.USER_MANAGE."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._users = UserRepository()
        self._audit = AuditService(db_factory, bus)

    def _guard_manage(self, actor: User | None, entity_id: str = "*") -> User:
        try:
            require(actor, Perm.USER_MANAGE)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor,
                permission=Perm.USER_MANAGE,
                entity_type="user",
                entity_id=entity_id,
            )
            raise
        assert actor is not None
        return actor

    def list_roles(self, actor: User | None) -> list[Role]:
        """List available roles for user creation forms."""
        self._guard_manage(actor)
        conn = self._db_factory.open()
        try:
            return self._users.list_roles(conn)
        finally:
            conn.close()

    def list_users(self, actor: User | None) -> list[User]:
        """List all non-deleted user accounts."""
        self._guard_manage(actor)
        conn = self._db_factory.open()
        try:
            return self._users.list_users(conn)
        finally:
            conn.close()

    def create_user(self, actor: User | None, data: UserCreate) -> User:
        """Create a new user after enforcing RBAC, username rules, and password policy."""
        authed_actor = self._guard_manage(actor)

        username = sanitize_text(data.username, max_length=64).lower()
        full_name = sanitize_text(data.full_name, max_length=120)
        if len(username) < 3 or not username.replace("_", "").replace(".", "").isalnum():
            raise ValidationError(
                "Username must be at least 3 characters (letters, digits, '.', '_').",
                field="username",
            )
        if len(full_name) < 2:
            raise ValidationError("Full name is required.", field="full_name")

        policy = check_policy(data.password, username=username)
        if not policy.ok:
            raise ValidationError(" ".join(policy.errors), field="password")

        with transaction(self._db_factory, self._bus) as tx:
            role = self._users.get_role_by_code(tx.conn, data.role_code)
            if role is None:
                raise NotFoundError(f"Role '{data.role_code.value}' does not exist.")

            try:
                user_id = self._users.insert_user(
                    tx.conn,
                    username=username,
                    full_name=full_name,
                    password_hash=hash_password(data.password),
                    role_id=role.id,
                    must_change_password=data.must_change_password,
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError(f"Username '{username}' is already taken.") from exc

            self._audit.record_in_tx(
                tx,
                user_id=authed_actor.id,
                action="USER_CREATED",
                entity_type="user",
                entity_id=str(user_id),
                after={
                    "username": username,
                    "full_name": full_name,
                    "role": data.role_code.value,
                },
            )
            tx.after_commit("user.created", user_id=user_id, username=username)
            created = self._users.get_by_id(tx.conn, user_id)

        assert created is not None
        return created

    def set_active(self, actor: User | None, target_user_id: int, is_active: bool) -> User:
        """Activate or deactivate a user account while preventing self-lockout."""
        authed_actor = self._guard_manage(actor, entity_id=str(target_user_id))
        if authed_actor.id == target_user_id and not is_active:
            raise ConflictError("You cannot deactivate your own active administrator account.")

        with transaction(self._db_factory, self._bus) as tx:
            target = self._users.get_by_id(tx.conn, target_user_id)
            if target is None:
                raise NotFoundError(f"User {target_user_id} not found.")

            self._users.set_active(tx.conn, target_user_id, is_active)
            self._audit.record_in_tx(
                tx,
                user_id=authed_actor.id,
                action="USER_ACTIVATED" if is_active else "USER_DEACTIVATED",
                entity_type="user",
                entity_id=str(target_user_id),
                before={"is_active": target.is_active},
                after={"is_active": is_active},
            )
            tx.after_commit("user.updated", user_id=target_user_id)
            updated = self._users.get_by_id(tx.conn, target_user_id)

        assert updated is not None
        return updated

    def update_role(self, actor: User | None, target_user_id: int, role_code: RoleCode) -> User:
        """Change a user's RBAC role with before/after diff auditing."""
        authed_actor = self._guard_manage(actor, entity_id=str(target_user_id))

        with transaction(self._db_factory, self._bus) as tx:
            target = self._users.get_by_id(tx.conn, target_user_id)
            if target is None:
                raise NotFoundError(f"User {target_user_id} not found.")
            role = self._users.get_role_by_code(tx.conn, role_code)
            if role is None:
                raise NotFoundError(f"Role '{role_code.value}' does not exist.")

            self._users.update_role(tx.conn, target_user_id, role.id)
            self._audit.record_in_tx(
                tx,
                user_id=authed_actor.id,
                action="USER_ROLE_UPDATED",
                entity_type="user",
                entity_id=str(target_user_id),
                before={"role": target.role_code.value},
                after={"role": role_code.value},
            )
            tx.after_commit("user.updated", user_id=target_user_id)
            updated = self._users.get_by_id(tx.conn, target_user_id)

        assert updated is not None
        return updated
    def delete_user(self, actor: User | None, target_user_id: int) -> None:
        require(actor, Perm.USER_MANAGE)
        if actor is not None and actor.id == target_user_id:
            raise ValidationError("You cannot delete your own currently signed-in account.")
        try:
            with transaction(self._db_factory, self._bus) as tx:
                target = self._users.get_by_id(tx.conn, target_user_id)
                if target is None:
                    raise NotFoundError(f"User {target_user_id} not found.")
                if not self._users.delete_user(tx.conn, target_user_id):
                    raise NotFoundError(f"User {target_user_id} not found.")
                self._audit.record_in_tx(
                    tx,
                    user_id=actor.id if actor else None,
                    action="USER_DELETED",
                    entity_type="user",
                    entity_id=str(target_user_id),
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(
                "Cannot permanently delete a user with audit/activity history. Use Toggle Active to deactivate instead."
            ) from exc
