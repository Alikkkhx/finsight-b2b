"""Explicit tenant predicates in addition to database RLS; no commits or authorization."""

from hashlib import sha256
from uuid import UUID

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from app.modules.auth.access.models import (
    Role,
    UserBranchGrant,
    UserPermission,
    UserRole,
    UserScope,
)
from app.modules.auth.access.schemas import AccessAssignment
from app.modules.auth.models import User
from app.modules.branches.models import Branch
from app.modules.organizations.models import Organization


def user_record(connection: Connection, org: UUID, user_id: UUID):
    return connection.execute(
        select(
            User.id,
            User.status,
            User.authorization_version,
            Organization.status.label("organization_status"),
        )
        .join(Organization, Organization.id == User.organization_id)
        .where(User.organization_id == org, User.id == user_id)
    ).one_or_none()


def assignment(connection: Connection, org: UUID, user_id: UUID) -> AccessAssignment:
    return assignments(connection, org, (user_id,))[user_id]


def assignments(
    connection: Connection, org: UUID, user_ids: tuple[UUID, ...]
) -> dict[UUID, AccessAssignment]:
    if not user_ids:
        return {}

    def values(model, column):
        grouped = {user_id: [] for user_id in user_ids}
        for user_id, value in connection.execute(
            select(model.user_id, column)
            .where(model.organization_id == org, model.user_id.in_(user_ids))
            .order_by(column)
        ):
            grouped[user_id].append(value)
        return grouped

    modes = values(UserScope, UserScope.scope_mode)
    roles = values(UserRole, UserRole.role_code)
    branches = values(UserBranchGrant, UserBranchGrant.branch_id)
    permissions = values(UserPermission, UserPermission.permission_code)
    return {
        user_id: AccessAssignment(
            roles=tuple(roles[user_id]),
            scope_mode=modes[user_id][0] if modes[user_id] else "assigned",
            branch_ids=tuple(branches[user_id]),
            permissions=tuple(permissions[user_id]),
        )
        for user_id in user_ids
    }


def branches(connection: Connection, org: UUID) -> frozenset[UUID]:
    return frozenset(connection.scalars(select(Branch.id).where(Branch.organization_id == org)))


def lock_organization(connection: Connection, org: UUID) -> bool:
    connection.execute(
        text("SELECT pg_advisory_xact_lock(CAST(:key AS bigint))"), {"key": lock_key(org)}
    )
    return connection.scalar(select(Organization.id).where(Organization.id == org)) is not None


def lock_access_read(connection: Connection, org: UUID) -> bool:
    return connection.scalar(
        text("SELECT pg_try_advisory_xact_lock_shared(CAST(:key AS bigint))"),
        {"key": lock_key(org)},
    )


def try_lock_access_write(connection: Connection, org: UUID) -> bool:
    return connection.scalar(
        text("SELECT pg_try_advisory_xact_lock(CAST(:key AS bigint))"),
        {"key": lock_key(org)},
    )


def lock_key(org: UUID) -> int:
    """Stable namespaced 64-bit lock key; collisions cause contention, never data access."""
    return int.from_bytes(
        sha256(b"finsight.bank-access.v1\0" + org.bytes).digest()[:8], signed=True
    )


def active_admins(connection: Connection, org: UUID) -> int:
    return connection.scalar(
        select(func.count())
        .select_from(UserRole)
        .join(
            User, (User.organization_id == UserRole.organization_id) & (User.id == UserRole.user_id)
        )
        .where(
            UserRole.organization_id == org,
            UserRole.role_code == "organization_admin",
            User.status == "active",
        )
    )


def replace(connection: Connection, org: UUID, user_id: UUID, plan: AccessAssignment):
    for model in (UserBranchGrant, UserPermission, UserRole, UserScope):
        connection.execute(
            delete(model).where(model.organization_id == org, model.user_id == user_id)
        )
    connection.execute(
        insert(UserScope).values(
            organization_id=org,
            user_id=user_id,
            scope_mode=plan.scope_mode,
        )
    )
    if plan.roles:
        connection.execute(
            insert(Role)
            .values([{"organization_id": org, "code": code} for code in plan.roles])
            .on_conflict_do_nothing()
        )
        connection.execute(
            insert(UserRole),
            [
                {"organization_id": org, "user_id": user_id, "role_code": code}
                for code in plan.roles
            ],
        )
    if plan.branch_ids:
        connection.execute(
            insert(UserBranchGrant),
            [
                {"organization_id": org, "user_id": user_id, "branch_id": branch}
                for branch in plan.branch_ids
            ],
        )
    if plan.permissions:
        connection.execute(
            insert(UserPermission),
            [
                {"organization_id": org, "user_id": user_id, "permission_code": code}
                for code in plan.permissions
            ],
        )


def bump_version(
    connection: Connection, org: UUID, user_id: UUID, *, expected_version: int, deactivate=False
) -> int | None:
    changes = {"authorization_version": User.authorization_version + 1}
    if deactivate:
        changes["status"] = "inactive"
    return connection.scalar(
        update(User)
        .where(
            User.organization_id == org,
            User.id == user_id,
            User.authorization_version == expected_version,
        )
        .values(**changes)
        .returning(User.authorization_version)
    )
