"""Tenant-owned job, execution attempt and outbox metadata."""

from datetime import datetime
from typing import Literal, get_args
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

JobState = Literal["queued", "running", "succeeded", "failed", "cancelled"]
AttemptState = Literal["running", "succeeded", "failed", "cancelled"]
JobErrorCode = Literal[
    "SOURCE_UNAVAILABLE",
    "DATASET_SOURCE_MISMATCH",
    "INVALID_CSV",
    "CSV_LIMIT_EXCEEDED",
    "PROCESSING_TIMEOUT",
    "ACCESS_DENIED",
    "INTERNAL_ERROR",
]

_ERROR_CODES = ",".join(f"'{code}'" for code in get_args(JobErrorCode))
_ERROR_CHECK = f"error_code IS NULL OR error_code IN ({_ERROR_CODES})"


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "requested_by"],
            ["app.users.organization_id", "app.users.id"],
            name="fk_jobs_requester",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "dataset_version_id"],
            [
                "app.dataset_versions.organization_id",
                "app.dataset_versions.branch_id",
                "app.dataset_versions.id",
            ],
            name="fk_jobs_dataset_version",
        ),
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_jobs_org_branch_id"),
        Index("ix_jobs_requester", "organization_id", "requested_by"),
        Index("ix_jobs_dataset_version", "organization_id", "branch_id", "dataset_version_id"),
        CheckConstraint("kind = 'parse_file'", name="kind_valid"),
        CheckConstraint("delimiter IN ('comma','semicolon','tab')", name="delimiter_valid"),
        CheckConstraint(_ERROR_CHECK, name="error_code_valid"),
        CheckConstraint(
            "isfinite(created_at) "
            "AND (started_at IS NULL OR (isfinite(started_at) AND started_at >= created_at)) "
            "AND (finished_at IS NULL OR (isfinite(finished_at) "
            "AND finished_at >= COALESCE(started_at, created_at)))",
            name="chronology",
        ),
        CheckConstraint(
            "((state = 'queued' AND finished_at IS NULL) "
            "OR (state = 'running' AND started_at IS NOT NULL AND finished_at IS NULL) "
            "OR (state = 'succeeded' AND started_at IS NOT NULL AND finished_at IS NOT NULL) "
            "OR (state IN ('failed','cancelled') AND finished_at IS NOT NULL)) "
            "AND ((state = 'failed') = (error_code IS NOT NULL))",
            name="state_consistent",
        ),
        CheckConstraint(
            "(parsed_rows IS NULL AND parsed_columns IS NULL) "
            "OR (state = 'succeeded' AND parsed_rows IS NOT NULL "
            "AND parsed_columns IS NOT NULL AND parsed_rows BETWEEN 0 AND 100000 "
            "AND parsed_columns BETWEEN 1 AND 64)",
            name="parse_counts",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    organization_id: Mapped[UUID]
    branch_id: Mapped[UUID]
    requested_by: Mapped[UUID]
    dataset_version_id: Mapped[UUID]
    kind: Mapped[str] = mapped_column(String(24), server_default=text("'parse_file'"))
    delimiter: Mapped[str] = mapped_column(String(12))
    state: Mapped[str] = mapped_column(String(12), server_default=text("'queued'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("clock_timestamp()")
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(32))
    parsed_rows: Mapped[int | None]
    parsed_columns: Mapped[int | None]


class JobAttempt(Base):
    __tablename__ = "job_attempts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "job_id"],
            ["app.jobs.organization_id", "app.jobs.branch_id", "app.jobs.id"],
            name="fk_job_attempts_job",
        ),
        UniqueConstraint(
            "organization_id",
            "branch_id",
            "job_id",
            "ordinal",
            name="uq_job_attempts_job_ordinal",
        ),
        CheckConstraint("ordinal BETWEEN 1 AND 3", name="ordinal_valid"),
        CheckConstraint(_ERROR_CHECK, name="error_code_valid"),
        CheckConstraint(
            "isfinite(started_at) "
            "AND (finished_at IS NULL OR (isfinite(finished_at) AND finished_at >= started_at))",
            name="chronology",
        ),
        CheckConstraint(
            "((state = 'running' AND finished_at IS NULL) "
            "OR (state IN ('succeeded','failed','cancelled') AND finished_at IS NOT NULL)) "
            "AND ((state = 'failed') = (error_code IS NOT NULL))",
            name="state_consistent",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    organization_id: Mapped[UUID]
    branch_id: Mapped[UUID]
    job_id: Mapped[UUID]
    ordinal: Mapped[int]
    state: Mapped[str] = mapped_column(String(12), server_default=text("'running'"))
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("clock_timestamp()")
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(32))


class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "job_id"],
            ["app.jobs.organization_id", "app.jobs.branch_id", "app.jobs.id"],
            name="fk_outbox_events_job",
        ),
        UniqueConstraint(
            "organization_id",
            "branch_id",
            "job_id",
            "event_type",
            name="uq_outbox_events_job_type",
        ),
        Index(
            "ix_outbox_events_pending",
            "organization_id",
            "available_at",
            "id",
            postgresql_where=text("published_at IS NULL"),
        ),
        CheckConstraint("event_type = 'job.requested'", name="event_type_valid"),
        CheckConstraint(
            "isfinite(created_at) AND isfinite(available_at) AND available_at >= created_at "
            "AND (published_at IS NULL "
            "OR (isfinite(published_at) AND published_at >= available_at))",
            name="chronology",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    organization_id: Mapped[UUID]
    branch_id: Mapped[UUID]
    job_id: Mapped[UUID]
    event_type: Mapped[str] = mapped_column(String(24), server_default=text("'job.requested'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class JobRoute(Base):
    """Private scheduler index, accessed only through bounded functions."""

    __tablename__ = "job_routes"
    __table_args__ = (
        Index(
            "ix_job_routes_due",
            "wake_at",
            "job_id",
            postgresql_where=text("wake_at IS NOT NULL"),
        ),
        CheckConstraint("wake_at IS NULL OR isfinite(wake_at)", name="wake_at_finite"),
    )

    job_id: Mapped[UUID] = mapped_column(
        ForeignKey("app.jobs.id", ondelete="CASCADE"), primary_key=True
    )
    organization_id: Mapped[UUID]
    wake_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
