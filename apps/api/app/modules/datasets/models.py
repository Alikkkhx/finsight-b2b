"""Tenant-owned dataset identities and metadata for immutable source versions."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.metadata import Base


class Dataset(Base):
    __tablename__ = "datasets"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["app.branches.organization_id", "app.branches.id"],
            name="fk_datasets_branch",
        ),
        ForeignKeyConstraint(
            ["organization_id", "uploaded_by"],
            ["app.users.organization_id", "app.users.id"],
            name="fk_datasets_uploader",
        ),
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_datasets_org_branch_id"),
        Index("ix_datasets_uploader", "organization_id", "uploaded_by"),
        CheckConstraint(
            "kind IN ('applications','decisions','loans','disbursements','loan_snapshots',"
            "'customer_loan_links','customer_segments','payment_schedules',"
            "'payment_obligations','payments','payment_allocations','kpi_targets')",
            name="kind_valid",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    organization_id: Mapped[UUID]
    branch_id: Mapped[UUID]
    uploaded_by: Mapped[UUID]
    kind: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class DatasetVersion(Base):
    __tablename__ = "dataset_versions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "dataset_id"],
            ["app.datasets.organization_id", "app.datasets.branch_id", "app.datasets.id"],
            name="fk_dataset_versions_dataset",
        ),
        UniqueConstraint(
            "organization_id", "branch_id", "id", name="uq_dataset_versions_org_branch_id"
        ),
        UniqueConstraint(
            "organization_id",
            "branch_id",
            "dataset_id",
            "ordinal",
            name="uq_dataset_versions_dataset_ordinal",
        ),
        UniqueConstraint("storage_key", name="uq_dataset_versions_storage_key"),
        CheckConstraint("ordinal > 0", name="ordinal_positive"),
        CheckConstraint("schema_version > 0", name="schema_version_positive"),
        CheckConstraint(
            "mapping_version IS NULL OR mapping_version > 0", name="mapping_version_positive"
        ),
        CheckConstraint("checksum ~ '^[0-9a-f]{64}$'", name="checksum_valid"),
        CheckConstraint(
            "storage_key ~ ('^organizations/' || organization_id::text || '/objects/"
            "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')",
            name="storage_key_valid",
        ),
        CheckConstraint(
            "file_name ~ '[^[:space:]]' AND file_name NOT IN ('.', '..') "
            "AND position('/' IN file_name) = 0 AND position(chr(92) IN file_name) = 0 "
            "AND file_name !~ '[[:cntrl:]]'",
            name="file_name_valid",
        ),
        CheckConstraint("size >= 0", name="size_nonnegative"),
        CheckConstraint(
            "record_count IS NULL OR record_count >= 0", name="record_count_nonnegative"
        ),
        CheckConstraint(
            "state IN ('uploaded','parsing','mapping_required','mapped','validating',"
            "'validated','rejected','importing','imported','failed')",
            name="state_valid",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    organization_id: Mapped[UUID]
    branch_id: Mapped[UUID]
    dataset_id: Mapped[UUID]
    ordinal: Mapped[int]
    schema_version: Mapped[int]
    mapping_version: Mapped[int | None]
    checksum: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(95))
    file_name: Mapped[str] = mapped_column(String(255))
    size: Mapped[int] = mapped_column(BigInteger)
    record_count: Mapped[int | None] = mapped_column(BigInteger)
    state: Mapped[str] = mapped_column(String(24), server_default=text("'uploaded'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
