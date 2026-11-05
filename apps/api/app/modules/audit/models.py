"""Append-only for runtime: ownership and retention privileges remain separate."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.metadata import Base
from app.modules.audit.policy import EVENT_CHECK, METADATA_CHECK


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "actor_id"],
            ["app.users.organization_id", "app.users.id"],
            name="fk_audit_logs_actor",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["app.branches.organization_id", "app.branches.id"],
            name="fk_audit_logs_branch",
        ),
        CheckConstraint("actor_kind IN ('user','system','anonymous')", name="actor_kind_valid"),
        CheckConstraint(
            "action IN ('user.create','user.update','access.check')", name="action_valid"
        ),
        CheckConstraint(
            "resource_type IN ('user','organization','branch')", name="resource_type_valid"
        ),
        CheckConstraint("outcome IN ('succeeded','denied')", name="outcome_valid"),
        CheckConstraint(METADATA_CHECK, name="metadata_safe"),
        CheckConstraint(EVENT_CHECK, name="event_consistent"),
        Index("ix_audit_logs_timeline", "organization_id", "occurred_at", "id"),
        Index("ix_audit_logs_request", "organization_id", "request_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("app.organizations.id"))
    actor_kind: Mapped[str] = mapped_column(String(16))
    actor_id: Mapped[UUID | None]
    branch_id: Mapped[UUID | None]
    action: Mapped[str] = mapped_column(String(32))
    resource_type: Mapped[str] = mapped_column(String(16))
    resource_id: Mapped[UUID]
    outcome: Mapped[str] = mapped_column(String(16))
    request_id: Mapped[UUID]
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("clock_timestamp()")
    )
    event_metadata: Mapped[dict] = mapped_column(
        "metadata", JSONB, server_default=text("'{\"changed_fields\":[]}'::jsonb")
    )
