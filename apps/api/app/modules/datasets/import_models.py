"""Scoped import batches and their canonical staging rows."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.metadata import Base


class ImportRun(Base):
    __tablename__ = "import_runs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "dataset_version_id", "mapping_version"],
            [
                "app.quality_reports.organization_id",
                "app.quality_reports.branch_id",
                "app.quality_reports.dataset_version_id",
                "app.quality_reports.mapping_version",
            ],
            name="fk_import_runs_quality",
        ),
        UniqueConstraint("organization_id", "branch_id", "id", name="uq_import_runs_scope_id"),
        CheckConstraint("row_count BETWEEN 0 AND 100000", name="row_count_valid"),
    )

    organization_id: Mapped[UUID] = mapped_column(primary_key=True)
    branch_id: Mapped[UUID] = mapped_column(primary_key=True)
    dataset_version_id: Mapped[UUID] = mapped_column(primary_key=True)
    mapping_version: Mapped[int] = mapped_column(primary_key=True)
    id: Mapped[UUID] = mapped_column(server_default=text("gen_random_uuid()"), unique=True)
    row_count: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("clock_timestamp()")
    )


class StagedDisbursement(Base):
    __tablename__ = "staged_disbursements"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "import_id"],
            ["app.import_runs.organization_id", "app.import_runs.branch_id", "app.import_runs.id"],
            name="fk_staged_disbursements_import",
        ),
        CheckConstraint("row_number BETWEEN 2 AND 100001", name="row_number_valid"),
        CheckConstraint(
            "amount BETWEEN 0 AND 999999999999999999.99",
            name="amount_valid",
        ),
        CheckConstraint("currency = 'KZT' AND status = 'posted'", name="domain_valid"),
        CheckConstraint("isfinite(disbursement_at)", name="timestamp_finite"),
        CheckConstraint(
            "length(btrim(event_key)) > 0 AND length(btrim(loan_key)) > 0 "
            "AND length(btrim(application_key)) > 0",
            name="required_keys",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(primary_key=True)
    branch_id: Mapped[UUID] = mapped_column(primary_key=True)
    import_id: Mapped[UUID] = mapped_column(primary_key=True)
    row_number: Mapped[int] = mapped_column(primary_key=True)
    event_key: Mapped[str] = mapped_column(Text)
    loan_key: Mapped[str] = mapped_column(Text)
    application_key: Mapped[str] = mapped_column(Text)
    disbursement_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(8))
