"""Organization records; their id is the tenant boundary itself."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.metadata import Base


class Organization(Base):
    __tablename__ = "organizations"
    __table_args__ = (
        UniqueConstraint("slug"),
        CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="slug_valid"),
        CheckConstraint("name ~ '[^[:space:]]'", name="name_not_blank"),
        CheckConstraint("status IN ('active', 'inactive')", name="status_valid"),
        CheckConstraint("currency = 'KZT'", name="currency_supported"),
        CheckConstraint("timezone = 'Asia/Almaty'", name="timezone_supported"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    slug: Mapped[str] = mapped_column(String(63))
    name: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(16), server_default=text("'active'"))
    currency: Mapped[str] = mapped_column(String(3), server_default=text("'KZT'"))
    timezone: Mapped[str] = mapped_column(String(64), server_default=text("'Asia/Almaty'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
