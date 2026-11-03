"""Tenant-owned branches; composite identity supports future tenant-safe references."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.metadata import Base


class Branch(Base):
    __tablename__ = "branches"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_branches_organization_id_id"),
        UniqueConstraint(
            "organization_id", "branch_code", name="uq_branches_organization_id_branch_code"
        ),
        CheckConstraint("branch_code ~ '^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$'", name="code_valid"),
        CheckConstraint("name ~ '[^[:space:]]'", name="name_not_blank"),
        CheckConstraint("region IS NULL OR region ~ '[^[:space:]]'", name="region_not_blank"),
        CheckConstraint("status IN ('active', 'inactive')", name="status_valid"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("app.organizations.id"))
    branch_code: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(255))
    region: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(16), server_default=text("'active'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
