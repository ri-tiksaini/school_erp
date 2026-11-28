"""Seeds the canonical RBAC roles into the roles table."""

from __future__ import annotations

from db.engine import ConnectionFactory
from db.repositories.user_repository import UserRepository
from db.transaction import transaction
from models.enums import RoleCode
from models.user import Role

_DEFAULT_ROLES: tuple[tuple[RoleCode, str, str], ...] = (
    (RoleCode.ADMIN, "Administrator", "Full system access including users, backups, and settings."),
    (RoleCode.PRINCIPAL, "Principal", "School-wide academic, staff, fee waiver, and audit visibility."),
    (RoleCode.ACCOUNTANT, "Accountant", "Fee structures, collections, refunds, payroll, and finance reports."),
    (RoleCode.TEACHER, "Teacher", "Section-scoped student profiles, attendance, marks, and report cards."),
    (RoleCode.LIBRARIAN, "Librarian", "Library catalog, circulation, and overdue fine management."),
    (RoleCode.CLERK, "Office Clerk", "Admissions, student records, enrollment, transport, and inventory."),
)


def seed_roles(db_factory: ConnectionFactory) -> list[Role]:
    """Ensure all canonical RoleCode entries exist in SQLite."""
    repo = UserRepository()
    roles: list[Role] = []
    with transaction(db_factory) as tx:
        for code, name, desc in _DEFAULT_ROLES:
            roles.append(repo.upsert_role(tx.conn, code=code, name=name, description=desc))
    return roles
