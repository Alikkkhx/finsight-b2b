"""Tenant session families and retained single-use refresh credential hashes."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.metadata import Base


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_auth_sessions_organization_id_id"),
        ForeignKeyConstraint(
            ["organization_id", "user_id"],
            ["app.users.organization_id", "app.users.id"],
            name="fk_auth_sessions_user",
        ),
        CheckConstraint("authorization_version >= 1", name="authorization_version_positive"),
        CheckConstraint(
            "expires_at > created_at AND expires_at <= created_at + interval '7 days'",
            name="expiry_bounded",
        ),
        CheckConstraint(
            "(revoked_at IS NULL AND revocation_reason IS NULL) OR "
            "(revoked_at IS NOT NULL AND revocation_reason IS NOT NULL AND "
            "revoked_at >= created_at AND revocation_reason IN "
            "('logout','reuse','authorization_changed','inactive'))",
            name="revocation_consistent",
        ),
        Index("ix_auth_sessions_user", "organization_id", "user_id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("app.organizations.id"))
    user_id: Mapped[UUID]
    authorization_version: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("clock_timestamp()")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revocation_reason: Mapped[str | None] = mapped_column(String(32))


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "session_id"],
            ["app.auth_sessions.organization_id", "app.auth_sessions.id"],
            name="fk_refresh_tokens_session",
        ),
        UniqueConstraint("secret_hash", name="uq_refresh_tokens_secret_hash"),
        CheckConstraint("secret_hash ~ '^[0-9a-f]{64}$'", name="hash_valid"),
        CheckConstraint(
            "consumed_at IS NULL OR consumed_at >= created_at", name="consumption_valid"
        ),
        Index("ix_refresh_tokens_session", "organization_id", "session_id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("app.organizations.id"))
    session_id: Mapped[UUID]
    secret_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("clock_timestamp()")
    )
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
