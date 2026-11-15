"""Private, tenant-owned reservation for the single dataset upload route."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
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


class DatasetUpload(Base):
    __tablename__ = "dataset_uploads"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["app.branches.organization_id", "app.branches.id"],
            name="fk_dataset_uploads_branch",
        ),
        ForeignKeyConstraint(
            ["organization_id", "actor_id"],
            ["app.users.organization_id", "app.users.id"],
            name="fk_dataset_uploads_actor",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "result_version_id"],
            [
                "app.dataset_versions.organization_id",
                "app.dataset_versions.branch_id",
                "app.dataset_versions.id",
            ],
            name="fk_dataset_uploads_result_version",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "result_job_id"],
            ["app.jobs.organization_id", "app.jobs.branch_id", "app.jobs.id"],
            name="fk_dataset_uploads_result_job",
        ),
        CheckConstraint(
            "result_job_id IS NULL OR result_version_id IS NOT NULL",
            name="job_requires_version",
        ),
        UniqueConstraint("storage_key", name="uq_dataset_uploads_storage_key"),
        Index(
            "ix_dataset_uploads_branch_version", "organization_id", "branch_id", "result_version_id"
        ),
        CheckConstraint(
            "idempotency_key_hash ~ '^[0-9a-f]{64}$'", name="idempotency_key_hash_valid"
        ),
        CheckConstraint("request_hash ~ '^[0-9a-f]{64}$'", name="request_hash_valid"),
        CheckConstraint(
            "storage_key ~ ('^organizations/' || organization_id::text || '/objects/"
            "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')",
            name="storage_key_valid",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("app.organizations.id"), primary_key=True
    )
    actor_id: Mapped[UUID] = mapped_column(primary_key=True)
    idempotency_key_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    branch_id: Mapped[UUID]
    request_hash: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(95))
    result_version_id: Mapped[UUID | None]
    result_job_id: Mapped[UUID | None]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
