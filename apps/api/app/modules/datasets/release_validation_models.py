"""Immutable coverage references and release validation results."""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.metadata import Base


class CoverageControl(Base):
    __tablename__ = "coverage_controls"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["app.branches.organization_id", "app.branches.id"],
            name="fk_coverage_controls_branch",
        ),
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_coverage_controls_scope"),
        CheckConstraint(
            "coverage_start >= DATE '0001-01-01' AND as_of <= DATE '9999-12-31' "
            "AND coverage_start <= as_of",
            name="coverage_valid",
        ),
        CheckConstraint("profile = 'disbursement-release-v1'", name="profile_valid"),
        CheckConstraint(
            "reference ~ '^[A-Za-z0-9._~-]{1,128}$' AND checksum ~ '^[0-9a-f]{64}$'",
            name="identity_valid",
        ),
        CheckConstraint(
            "jsonb_typeof(expected) = 'object' AND octet_length(expected::text) <= 2048",
            name="expected_bounded",
        ),
    )
    organization_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    branch_id: Mapped[UUID]
    reference: Mapped[str] = mapped_column(String(128))
    coverage_start: Mapped[date]
    as_of: Mapped[date]
    profile: Mapped[str] = mapped_column(String(32))
    checksum: Mapped[str] = mapped_column(String(64))
    expected: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("clock_timestamp()")
    )


class ReleaseValidation(Base):
    __tablename__ = "release_validations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "release_id"],
            [
                "app.data_releases.organization_id",
                "app.data_releases.branch_id",
                "app.data_releases.id",
            ],
            name="fk_release_validations_release",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "control_id"],
            [
                "app.coverage_controls.organization_id",
                "app.coverage_controls.branch_id",
                "app.coverage_controls.id",
            ],
            name="fk_release_validations_control",
        ),
        CheckConstraint("rules_version = 1", name="rules_valid"),
        CheckConstraint(
            "input_checksum ~ '^[0-9a-f]{64}$' AND error_count BETWEEN 0 AND 1000000",
            name="result_valid",
        ),
        CheckConstraint(
            "CASE WHEN jsonb_typeof(errors) = 'array' THEN "
            "jsonb_array_length(errors) = LEAST(error_count,1000) "
            "AND octet_length(errors::text) <= 200000 ELSE false END",
            name="errors_bounded",
        ),
    )
    organization_id: Mapped[UUID] = mapped_column(primary_key=True)
    release_id: Mapped[UUID] = mapped_column(primary_key=True)
    branch_id: Mapped[UUID]
    control_id: Mapped[UUID | None]
    id: Mapped[UUID] = mapped_column(server_default=text("gen_random_uuid()"), unique=True)
    rules_version: Mapped[int]
    input_checksum: Mapped[str] = mapped_column(String(64))
    error_count: Mapped[int]
    errors: Mapped[list[dict]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("clock_timestamp()")
    )
