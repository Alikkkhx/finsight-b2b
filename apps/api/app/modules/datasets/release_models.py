"""A draft manifest scoped to one branch and exact source versions."""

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
from sqlalchemy.orm import Mapped, mapped_column

from app.db.metadata import Base


class DataRelease(Base):
    __tablename__ = "data_releases"
    __table_args__ = (
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_data_releases_scope"),
        ForeignKeyConstraint(
            ["organization_id", "created_by"],
            ["app.users.organization_id", "app.users.id"],
            name="fk_data_releases_actor",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "disbursement_import_id"],
            ["app.import_runs.organization_id", "app.import_runs.branch_id", "app.import_runs.id"],
            name="fk_data_releases_import",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "applications_version_id"],
            [
                "app.dataset_versions.organization_id",
                "app.dataset_versions.branch_id",
                "app.dataset_versions.id",
            ],
            name="fk_data_releases_applications",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "loans_version_id"],
            [
                "app.dataset_versions.organization_id",
                "app.dataset_versions.branch_id",
                "app.dataset_versions.id",
            ],
            name="fk_data_releases_loans",
        ),
        UniqueConstraint(
            "organization_id",
            "created_by",
            "idempotency_key_hash",
            name="uq_data_releases_request",
        ),
        CheckConstraint("state = 'draft'", name="state_valid"),
        CheckConstraint(
            "coverage_start >= DATE '0001-01-01' AND as_of <= DATE '9999-12-31' "
            "AND coverage_start <= as_of",
            name="coverage_valid",
        ),
        CheckConstraint(
            "applications_delimiter IN ('comma','semicolon','tab') "
            "AND loans_delimiter IN ('comma','semicolon','tab')",
            name="delimiters_valid",
        ),
        CheckConstraint(
            "idempotency_key_hash ~ '^[0-9a-f]{64}$' AND request_hash ~ '^[0-9a-f]{64}$'",
            name="hashes_valid",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    branch_id: Mapped[UUID]
    created_by: Mapped[UUID]
    disbursement_import_id: Mapped[UUID]
    applications_version_id: Mapped[UUID]
    applications_delimiter: Mapped[str] = mapped_column(String(9))
    loans_version_id: Mapped[UUID]
    loans_delimiter: Mapped[str] = mapped_column(String(9))
    coverage_start: Mapped[date]
    as_of: Mapped[date]
    state: Mapped[str] = mapped_column(String(12), server_default="draft")
    idempotency_key_hash: Mapped[str] = mapped_column(String(64))
    request_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("clock_timestamp()")
    )
