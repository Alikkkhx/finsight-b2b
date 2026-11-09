"""Immutable mappings tied to a specific dataset version."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.metadata import Base


class DatasetMapping(Base):
    __tablename__ = "dataset_mappings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "dataset_version_id"],
            [
                "app.dataset_versions.organization_id",
                "app.dataset_versions.branch_id",
                "app.dataset_versions.id",
            ],
            name="fk_dataset_mappings_dataset_version",
        ),
        ForeignKeyConstraint(
            ["organization_id", "created_by"],
            ["app.users.organization_id", "app.users.id"],
            name="fk_dataset_mappings_creator",
        ),
        UniqueConstraint(
            "organization_id", "branch_id", "id", name="uq_dataset_mappings_org_branch_id"
        ),
        UniqueConstraint(
            "organization_id",
            "branch_id",
            "dataset_version_id",
            "ordinal",
            name="uq_dataset_mappings_version_ordinal",
        ),
        Index("ix_dataset_mappings_creator", "organization_id", "created_by"),
        CheckConstraint("ordinal > 0", name="ordinal_positive"),
        CheckConstraint("schema_version > 0", name="schema_version_positive"),
        CheckConstraint("checksum ~ '^[0-9a-f]{64}$'", name="checksum_valid"),
        CheckConstraint("delimiter IN ('comma','semicolon','tab')", name="delimiter_valid"),
        CheckConstraint(
            "CASE WHEN jsonb_typeof(columns) = 'array' THEN "
            "jsonb_array_length(columns) BETWEEN 1 AND 64 "
            "AND octet_length(columns::text) <= 65536 ELSE false END",
            name="columns_bounded",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    organization_id: Mapped[UUID]
    branch_id: Mapped[UUID]
    dataset_version_id: Mapped[UUID]
    created_by: Mapped[UUID]
    ordinal: Mapped[int]
    schema_version: Mapped[int]
    checksum: Mapped[str] = mapped_column(String(64))
    delimiter: Mapped[str] = mapped_column(String(12))
    columns: Mapped[list[dict[str, object]]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
