"""Private server-owned routing and limiter metadata, not bank datasets."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.metadata import Base


class AuthRoute(Base):
    __tablename__ = "auth_routes"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_auth_routes_slug"),
        CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="slug_valid"),
    )
    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("app.organizations.id", ondelete="CASCADE"), primary_key=True
    )
    slug: Mapped[str] = mapped_column(String(63))


class AuthRateBucket(Base):
    __tablename__ = "auth_rate_limits"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('csrf_ip','login_ip','login_account','refresh_ip','logout_ip','me_ip')",
            name="kind_valid",
        ),
        CheckConstraint("key_digest ~ '^[0-9a-f]{64}$'", name="digest_valid"),
        CheckConstraint("attempts BETWEEN 1 AND 121", name="attempts_bounded"),
        Index("ix_auth_rate_limits_expiry", "expires_at"),
    )
    kind: Mapped[str] = mapped_column(String(32), primary_key=True)
    key_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    attempts: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
