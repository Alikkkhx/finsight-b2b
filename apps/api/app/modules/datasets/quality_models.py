"""Immutable data-quality results tied to one exact mapping revision."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.metadata import Base


class QualityReport(Base):
    __tablename__ = "quality_reports"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "dataset_version_id", "mapping_version"],
            [
                "app.dataset_mappings.organization_id",
                "app.dataset_mappings.branch_id",
                "app.dataset_mappings.dataset_version_id",
                "app.dataset_mappings.ordinal",
            ],
            name="fk_quality_reports_mapping",
        ),
        CheckConstraint(
            "row_count BETWEEN 0 AND 100000 AND error_count BETWEEN 0 AND row_count * 7",
            name="counts_valid",
        ),
        CheckConstraint(
            "CASE WHEN jsonb_typeof(errors) = 'array' THEN "
            "jsonb_array_length(errors) = LEAST(error_count,1000) "
            "AND octet_length(errors::text) <= 100000 ELSE false END",
            name="errors_bounded",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(primary_key=True)
    branch_id: Mapped[UUID] = mapped_column(primary_key=True)
    dataset_version_id: Mapped[UUID] = mapped_column(primary_key=True)
    mapping_version: Mapped[int] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(server_default=text("gen_random_uuid()"), unique=True)
    source_checksum: Mapped[str] = mapped_column(String(64))
    mapping_checksum: Mapped[str] = mapped_column(String(64))
    row_count: Mapped[int]
    error_count: Mapped[int]
    errors: Mapped[list[dict[str, str | int]]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("clock_timestamp()")
    )
