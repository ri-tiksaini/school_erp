"""Seeds the initial administrator account if the users table is empty."""

from __future__ import annotations

from db.engine import ConnectionFactory
from db.repositories.audit_repository import AuditRepository
from db.repositories.user_repository import UserRepository
from db.seed.seed_roles import seed_roles
from db.transaction import transaction
from models.enums import RoleCode
from models.user import User
from security.password_policy import hash_password

DEFAULT_ADMIN_USERNAME = "admin"
DEFAULT_ADMIN_PASSWORD = "Admin@123456"


def seed_admin(
    db_factory: ConnectionFactory,
    *,
    username: str = DEFAULT_ADMIN_USERNAME,
    password: str = DEFAULT_ADMIN_PASSWORD,
    full_name: str = "System Administrator",
) -> User | None:
    """Create the initial admin account only when no users exist yet."""
    seed_roles(db_factory)
    user_repo = UserRepository()
    audit_repo = AuditRepository()

    with transaction(db_factory) as tx:
        if user_repo.count_users(tx.conn) > 0:
            return None

        admin_role = user_repo.get_role_by_code(tx.conn, RoleCode.ADMIN)
        if admin_role is None:
            raise RuntimeError("ADMIN role was not seeded.")

        user_id = user_repo.insert_user(
            tx.conn,
            username=username,
            full_name=full_name,
            password_hash=hash_password(password),
            role_id=admin_role.id,
            must_change_password=False,
        )
        audit_repo.insert(
            tx.conn,
            user_id=user_id,
            action="SEED_ADMIN",
            entity_type="user",
            entity_id=str(user_id),
            after_json=f'{{"username": "{username}", "role": "ADMIN"}}',
            reason="Initial bootstrap administrator account",
        )
        return user_repo.get_by_id(tx.conn, user_id)
