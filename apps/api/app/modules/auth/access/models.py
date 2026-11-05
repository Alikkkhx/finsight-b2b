"""Tenant-owned bank roles and explicit grants; no platform-operator membership."""

from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.metadata import Base


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = (
        CheckConstraint(
            "code IN ('organization_admin','bank_analyst','branch_manager','viewer')",
            name="code_valid",
        ),
    )
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("app.organizations.id"), primary_key=True
    )
    code: Mapped[str] = mapped_column(String(32), primary_key=True)


class UserRole(Base):
    __tablename__ = "user_roles"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "user_id"],
            ["app.users.organization_id", "app.users.id"],
            name="fk_user_roles_user",
        ),
        ForeignKeyConstraint(
            ["organization_id", "role_code"],
            ["app.roles.organization_id", "app.roles.code"],
            name="fk_user_roles_role",
        ),
        Index("ix_user_roles_admins", "organization_id", "role_code", "user_id"),
    )
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("app.organizations.id"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    role_code: Mapped[str] = mapped_column(String(32), primary_key=True)


class UserScope(Base):
    __tablename__ = "user_scope"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "user_id"],
            ["app.users.organization_id", "app.users.id"],
            name="fk_user_scope_user",
        ),
        CheckConstraint("scope_mode IN ('assigned','all')", name="mode_valid"),
    )
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("app.organizations.id"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    scope_mode: Mapped[str] = mapped_column(String(16), server_default=text("'assigned'"))


class UserBranchGrant(Base):
    __tablename__ = "user_branch_grants"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "user_id"],
            ["app.users.organization_id", "app.users.id"],
            name="fk_user_branch_grants_user",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["app.branches.organization_id", "app.branches.id"],
            name="fk_user_branch_grants_branch",
        ),
    )
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("app.organizations.id"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    branch_id: Mapped[UUID] = mapped_column(primary_key=True)


class UserPermission(Base):
    __tablename__ = "user_permissions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "user_id"],
            ["app.users.organization_id", "app.users.id"],
            name="fk_user_permissions_user",
        ),
        CheckConstraint("permission_code = 'customer_evidence:read'", name="code_valid"),
    )
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("app.organizations.id"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    permission_code: Mapped[str] = mapped_column(String(64), primary_key=True)
