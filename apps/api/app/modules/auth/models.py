"""Tenant-owned account records; credentials never belong in public projections."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.metadata import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_users_organization_id_id"),
        UniqueConstraint(
            "organization_id", "normalized_email", name="uq_users_organization_id_normalized_email"
        ),
        CheckConstraint(
            'normalized_email = lower(normalized_email COLLATE "C") '
            "AND length(split_part(normalized_email, '@', 1)) <= 64 "
            "AND normalized_email ~ '^[a-z0-9!#$%&''*+/=?^_`{|}~-]+"
            "([.][a-z0-9!#$%&''*+/=?^_`{|}~-]+)*@"
            "[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?"
            "([.][a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$'",
            name="email_canonical",
        ),
        CheckConstraint("status IN ('active', 'inactive')", name="status_valid"),
        CheckConstraint("authorization_version >= 1", name="authorization_version_positive"),
        CheckConstraint(
            r"password_hash ~ '^\$argon2id\$v=19\$m=65536,t=3,p=4\$"
            r"[A-Za-z0-9+/]{22}\$[A-Za-z0-9+/]{43}$'",
            name="password_hash_envelope",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("app.organizations.id"))
    normalized_email: Mapped[str] = mapped_column(String(254, collation="C"))
    password_hash: Mapped[str] = mapped_column(String(256))
    status: Mapped[str] = mapped_column(String(16), server_default=text("'inactive'"))
    authorization_version: Mapped[int] = mapped_column(BigInteger, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
