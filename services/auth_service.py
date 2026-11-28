"""Authentication, lockout enforcement, and password rotation service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import getpass
import socket

from core.events import EventBus
from core.exceptions import NotFoundError, PermissionDenied, ValidationError
from core.permissions import Perm, require
from db.engine import ConnectionFactory
from db.repositories.user_repository import UserRepository
from db.transaction import transaction
from models.user import User
from security.input_sanitizer import sanitize_text
from security.password_policy import check_policy, hash_password, verify_password
from services.audit_service import AuditService

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15


def _parse_utc(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _format_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _machine_identity() -> tuple[str, str]:
    try:
        os_user = getpass.getuser()
    except Exception:
        os_user = "unknown"
    try:
        hostname = socket.gethostname()
    except Exception:
        hostname = "unknown"
    return os_user, hostname


class AuthService:
    """Manages login verification, 5-attempt lockout, password changes, and admin unlocks."""

    def __init__(self, db_factory: ConnectionFactory, bus: EventBus | None = None) -> None:
        self._db_factory = db_factory
        self._bus = bus
        self._users = UserRepository()
        self._audit = AuditService(db_factory, bus)

    def authenticate(
        self,
        username: str,
        password: str,
        *,
        now: datetime | None = None,
        client_ip: str | None = None,
    ) -> User:
        """Verify credentials, enforce lockout rules, and log every attempt."""
        clean_username = sanitize_text(username, max_length=64)
        if not clean_username or not password:
            raise ValidationError("Username and password are required.")

        current_time = now or datetime.now(timezone.utc)
        os_user, hostname = _machine_identity()

        with transaction(self._db_factory, self._bus) as tx:
            found = self._users.get_by_username_with_hash(tx.conn, clean_username)
            if found is None:
                self._users.record_login_attempt(
                    tx.conn,
                    username=clean_username,
                    succeeded=False,
                    os_user=os_user,
                    hostname=hostname,
                    client_ip=client_ip,
                )
                self._audit.record_in_tx(
                    tx,
                    user_id=None,
                    action="LOGIN_FAILED",
                    entity_type="user",
                    entity_id=clean_username,
                    reason="Unknown username",
                    client_ip=client_ip,
                )
                # Commit the failed attempt before raising!
                auth_error: Exception | None = ValidationError("Invalid username or password.")
                user_result: User | None = None
            else:
                user, stored_hash = found
                if not user.is_active:
                    self._users.record_login_attempt(
                        tx.conn,
                        username=clean_username,
                        succeeded=False,
                        os_user=os_user,
                        hostname=hostname,
                        client_ip=client_ip,
                    )
                    self._audit.record_in_tx(
                        tx,
                        user_id=user.id,
                        action="LOGIN_BLOCKED_INACTIVE",
                        entity_type="user",
                        entity_id=str(user.id),
                        reason="Account is deactivated",
                        client_ip=client_ip,
                    )
                    auth_error = PermissionDenied("This account is deactivated. Contact an administrator.")
                    user_result = None
                elif user.locked_until and _parse_utc(user.locked_until) > current_time:
                    self._users.record_login_attempt(
                        tx.conn,
                        username=clean_username,
                        succeeded=False,
                        os_user=os_user,
                        hostname=hostname,
                        client_ip=client_ip,
                    )
                    self._audit.record_in_tx(
                        tx,
                        user_id=user.id,
                        action="LOGIN_BLOCKED_LOCKED",
                        entity_type="user",
                        entity_id=str(user.id),
                        reason=f"Locked until {user.locked_until}",
                        client_ip=client_ip,
                    )
                    auth_error = PermissionDenied(
                        f"Account is locked due to failed logins until {user.locked_until}."
                    )
                    user_result = None
                elif not verify_password(password, stored_hash):
                    new_count = user.failed_login_count + 1
                    locked_until: str | None = None
                    if new_count >= MAX_FAILED_ATTEMPTS:
                        locked_until = _format_utc(current_time + timedelta(minutes=LOCKOUT_MINUTES))
                    self._users.update_login_failure(
                        tx.conn,
                        user.id,
                        failed_count=new_count,
                        locked_until=locked_until,
                    )
                    self._users.record_login_attempt(
                        tx.conn,
                        username=clean_username,
                        succeeded=False,
                        os_user=os_user,
                        hostname=hostname,
                        client_ip=client_ip,
                    )
                    self._audit.record_in_tx(
                        tx,
                        user_id=user.id,
                        action="ACCOUNT_LOCKED" if locked_until else "LOGIN_FAILED",
                        entity_type="user",
                        entity_id=str(user.id),
                        after={"failed_login_count": new_count, "locked_until": locked_until},
                        reason="Invalid password",
                        client_ip=client_ip,
                    )
                    if locked_until:
                        auth_error = PermissionDenied(
                            f"Too many failed attempts. Account locked for {LOCKOUT_MINUTES} minutes."
                        )
                    else:
                        auth_error = ValidationError("Invalid username or password.")
                    user_result = None
                else:
                    self._users.update_login_success(tx.conn, user.id)
                    self._users.record_login_attempt(
                        tx.conn,
                        username=clean_username,
                        succeeded=True,
                        os_user=os_user,
                        hostname=hostname,
                        client_ip=client_ip,
                    )
                    self._audit.record_in_tx(
                        tx,
                        user_id=user.id,
                        action="LOGIN_SUCCESS",
                        entity_type="user",
                        entity_id=str(user.id),
                        client_ip=client_ip,
                    )
                    tx.after_commit("auth.logged_in", user_id=user.id, username=user.username)
                    auth_error = None
                    user_result = self._users.get_by_id(tx.conn, user.id)

        if auth_error is not None:
            raise auth_error
        assert user_result is not None
        return user_result

    def change_password(self, actor: User, old_password: str, new_password: str) -> None:
        """Allow an authenticated user to change their own password after policy check."""
        policy = check_policy(new_password, username=actor.username)
        if not policy.ok:
            raise ValidationError(" ".join(policy.errors), field="new_password")

        with transaction(self._db_factory, self._bus) as tx:
            found = self._users.get_by_username_with_hash(tx.conn, actor.username)
            if found is None:
                raise NotFoundError("User account not found.")
            _, stored_hash = found
            if not verify_password(old_password, stored_hash):
                raise ValidationError("Current password is incorrect.", field="old_password")

            self._users.update_password(
                tx.conn,
                actor.id,
                password_hash=hash_password(new_password),
                must_change_password=False,
            )
            self._audit.record_in_tx(
                tx,
                user_id=actor.id,
                action="PASSWORD_CHANGED",
                entity_type="user",
                entity_id=str(actor.id),
            )
            tx.after_commit("user.password_changed", user_id=actor.id)

    def force_reset(self, actor: User | None, target_user_id: int) -> None:
        """Require a target user to change password on next login (admin only)."""
        try:
            require(actor, Perm.USER_MANAGE)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor,
                permission=Perm.USER_MANAGE,
                entity_type="user",
                entity_id=str(target_user_id),
            )
            raise

        with transaction(self._db_factory, self._bus) as tx:
            target = self._users.get_by_id(tx.conn, target_user_id)
            if target is None:
                raise NotFoundError(f"User {target_user_id} not found.")
            self._users.set_must_change_password(tx.conn, target_user_id, True)
            self._audit.record_in_tx(
                tx,
                user_id=actor.id if actor else None,
                action="FORCE_PASSWORD_RESET",
                entity_type="user",
                entity_id=str(target_user_id),
            )
            tx.after_commit("user.updated", user_id=target_user_id)

    def unlock_account(self, actor: User | None, target_user_id: int) -> None:
        """Clear lockout state on a target user account (admin only)."""
        try:
            require(actor, Perm.USER_MANAGE)
        except PermissionDenied:
            self._audit.record_denial(
                actor=actor,
                permission=Perm.USER_MANAGE,
                entity_type="user",
                entity_id=str(target_user_id),
            )
            raise

        with transaction(self._db_factory, self._bus) as tx:
            target = self._users.get_by_id(tx.conn, target_user_id)
            if target is None:
                raise NotFoundError(f"User {target_user_id} not found.")
            self._users.unlock_account(tx.conn, target_user_id)
            self._audit.record_in_tx(
                tx,
                user_id=actor.id if actor else None,
                action="UNLOCK_ACCOUNT",
                entity_type="user",
                entity_id=str(target_user_id),
            )
            tx.after_commit("user.updated", user_id=target_user_id)
