"""SQLite repository for roles, users, and login_attempts tables."""

from __future__ import annotations

import sqlite3

from db.repositories.base_repository import utc_now_iso
from models.enums import RoleCode
from models.user import Role, User


def _row_to_user(row: sqlite3.Row) -> User:
    return User(
        id=int(row["id"]),
        username=str(row["username"]),
        full_name=str(row["full_name"]),
        role_id=int(row["role_id"]),
        role_code=RoleCode(str(row["role_code"])),
        role_name=str(row["role_name"]),
        is_active=bool(row["is_active"]),
        must_change_password=bool(row["must_change_password"]),
        failed_login_count=int(row["failed_login_count"]),
        locked_until=row["locked_until"],
        last_login_at=row["last_login_at"],
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


class UserRepository:
    """Encapsulates all SQL access for users, roles, and login attempts."""

    def upsert_role(
        self,
        conn: sqlite3.Connection,
        *,
        code: RoleCode,
        name: str,
        description: str,
    ) -> Role:
        """Ensure a canonical role exists idempotently during seeding."""
        conn.execute(
            """
            INSERT INTO roles (code, name, description, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(code) DO UPDATE SET name = excluded.name, description = excluded.description;
            """,
            (code.value, name, description, utc_now_iso()),
        )
        row = conn.execute(
            "SELECT id, code, name, description FROM roles WHERE code = ?;",
            (code.value,),
        ).fetchone()
        return Role(
            id=int(row["id"]),
            code=RoleCode(str(row["code"])),
            name=str(row["name"]),
            description=str(row["description"]),
        )

    def get_role_by_code(self, conn: sqlite3.Connection, code: RoleCode) -> Role | None:
        """Lookup a role record by its RoleCode enum value."""
        row = conn.execute(
            "SELECT id, code, name, description FROM roles WHERE code = ?;",
            (code.value,),
        ).fetchone()
        if row is None:
            return None
        return Role(
            id=int(row["id"]),
            code=RoleCode(str(row["code"])),
            name=str(row["name"]),
            description=str(row["description"]),
        )

    def list_roles(self, conn: sqlite3.Connection) -> list[Role]:
        """Return all defined RBAC roles sorted by name."""
        rows = conn.execute(
            "SELECT id, code, name, description FROM roles ORDER BY id ASC;"
        ).fetchall()
        return [
            Role(
                id=int(r["id"]),
                code=RoleCode(str(r["code"])),
                name=str(r["name"]),
                description=str(r["description"]),
            )
            for r in rows
        ]

    def get_by_id(self, conn: sqlite3.Connection, user_id: int) -> User | None:
        """Fetch a non-deleted user by primary key."""
        row = conn.execute(
            """
            SELECT u.*, r.code AS role_code, r.name AS role_name
            FROM users u
            JOIN roles r ON r.id = u.role_id
            WHERE u.id = ? AND u.deleted_at IS NULL;
            """,
            (user_id,),
        ).fetchone()
        return _row_to_user(row) if row is not None else None

    def get_by_username_with_hash(
        self, conn: sqlite3.Connection, username: str
    ) -> tuple[User, str] | None:
        """Fetch a user plus password hash strictly for authentication checks."""
        row = conn.execute(
            """
            SELECT u.*, r.code AS role_code, r.name AS role_name
            FROM users u
            JOIN roles r ON r.id = u.role_id
            WHERE LOWER(u.username) = LOWER(?) AND u.deleted_at IS NULL;
            """,
            (username,),
        ).fetchone()
        if row is None:
            return None
        return _row_to_user(row), str(row["password_hash"])

    def count_users(self, conn: sqlite3.Connection) -> int:
        """Return count of non-deleted user accounts for first-run bootstrap checks."""
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM users WHERE deleted_at IS NULL;"
        ).fetchone()
        return int(row["cnt"])

    def list_users(self, conn: sqlite3.Connection) -> list[User]:
        """List all non-deleted users ordered by username."""
        rows = conn.execute(
            """
            SELECT u.*, r.code AS role_code, r.name AS role_name
            FROM users u
            JOIN roles r ON r.id = u.role_id
            WHERE u.deleted_at IS NULL
            ORDER BY u.username ASC;
            """
        ).fetchall()
        return [_row_to_user(row) for row in rows]

    def insert_user(
        self,
        conn: sqlite3.Connection,
        *,
        username: str,
        full_name: str,
        password_hash: str,
        role_id: int,
        must_change_password: bool,
    ) -> int:
        """Insert a new user account and return its generated ID."""
        now = utc_now_iso()
        cur = conn.execute(
            """
            INSERT INTO users (
                username, full_name, password_hash, role_id,
                is_active, must_change_password, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, 1, ?, ?, ?);
            """,
            (
                username,
                full_name,
                password_hash,
                role_id,
                1 if must_change_password else 0,
                now,
                now,
            ),
        )
        return int(cur.lastrowid)

    def update_login_success(self, conn: sqlite3.Connection, user_id: int) -> None:
        """Reset failure counters and record last_login_at upon successful login."""
        now = utc_now_iso()
        conn.execute(
            """
            UPDATE users
            SET failed_login_count = 0,
                locked_until = NULL,
                last_login_at = ?,
                updated_at = ?
            WHERE id = ?;
            """,
            (now, now, user_id),
        )

    def update_login_failure(
        self,
        conn: sqlite3.Connection,
        user_id: int,
        *,
        failed_count: int,
        locked_until: str | None,
    ) -> None:
        """Persist incremented failed-login counter and optional lockout expiry."""
        conn.execute(
            """
            UPDATE users
            SET failed_login_count = ?,
                locked_until = ?,
                updated_at = ?
            WHERE id = ?;
            """,
            (failed_count, locked_until, utc_now_iso(), user_id),
        )

    def record_login_attempt(
        self,
        conn: sqlite3.Connection,
        *,
        username: str,
        succeeded: bool,
        os_user: str,
        hostname: str,
        client_ip: str | None = None,
    ) -> None:
        """Log every login attempt for security auditing and lockout diagnostics."""
        conn.execute(
            """
            INSERT INTO login_attempts (
                username, succeeded, os_user, hostname, client_ip, attempted_at
            )
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (
                username,
                1 if succeeded else 0,
                os_user,
                hostname,
                client_ip,
                utc_now_iso(),
            ),
        )

    def update_password(
        self,
        conn: sqlite3.Connection,
        user_id: int,
        *,
        password_hash: str,
        must_change_password: bool = False,
    ) -> None:
        """Update a user's stored password hash and forced-reset flag."""
        conn.execute(
            """
            UPDATE users
            SET password_hash = ?,
                must_change_password = ?,
                updated_at = ?
            WHERE id = ?;
            """,
            (password_hash, 1 if must_change_password else 0, utc_now_iso(), user_id),
        )

    def set_must_change_password(
        self, conn: sqlite3.Connection, user_id: int, flag: bool
    ) -> None:
        """Mark whether a user must rotate their password on next login."""
        conn.execute(
            "UPDATE users SET must_change_password = ?, updated_at = ? WHERE id = ?;",
            (1 if flag else 0, utc_now_iso(), user_id),
        )

    def set_active(self, conn: sqlite3.Connection, user_id: int, is_active: bool) -> None:
        """Enable or disable a user account without deleting historical audit links."""
        conn.execute(
            "UPDATE users SET is_active = ?, updated_at = ? WHERE id = ?;",
            (1 if is_active else 0, utc_now_iso(), user_id),
        )

    def update_role(self, conn: sqlite3.Connection, user_id: int, role_id: int) -> None:
        """Reassign a user to a different RBAC role."""
        conn.execute(
            "UPDATE users SET role_id = ?, updated_at = ? WHERE id = ?;",
            (role_id, utc_now_iso(), user_id),
        )

    def unlock_account(self, conn: sqlite3.Connection, user_id: int) -> None:
        """Clear lockout state and reset failed login attempts."""
        conn.execute(
            """
            UPDATE users
            SET failed_login_count = 0, locked_until = NULL, updated_at = ?
            WHERE id = ?;
            """,
            (utc_now_iso(), user_id),
        )
    def delete_user(self, conn: sqlite3.Connection, user_id: int) -> bool:
        cur = conn.execute("DELETE FROM users WHERE id = ?;", (user_id,))
        return cur.rowcount > 0
