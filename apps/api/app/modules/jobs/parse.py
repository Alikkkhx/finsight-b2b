"""Authorize and process one fenced attempt of a queued CSV parse job."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import cast
from uuid import UUID

from sqlalchemy import Engine, and_, select, text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import load_settings
from app.db.tenant import tenant_transaction
from app.modules.auth.access.repository import lock_access_read
from app.modules.auth.access.service import AccessControlError, AccessDenied, current_access
from app.modules.branches.models import Branch
from app.modules.datasets.csv_preview import CsvDelimiter
from app.modules.datasets.dataset_source import (
    DatasetSource,
    DatasetSourceError,
    dataset_source_for,
    read_verified_csv,
)
from app.modules.jobs.models import Job, JobErrorCode
from app.storage.adapter import S3ObjectStore

_SOURCE_ERROR_CODES: dict[str, JobErrorCode] = {
    "SOURCE_UNAVAILABLE": "SOURCE_UNAVAILABLE",
    "DATASET_SOURCE_MISMATCH": "DATASET_SOURCE_MISMATCH",
    "INVALID_CSV": "INVALID_CSV",
    "CSV_LIMIT_EXCEEDED": "CSV_LIMIT_EXCEEDED",
    "SOURCE_TIMEOUT": "PROCESSING_TIMEOUT",
}


class ParseJobError(RuntimeError):
    """Safe technical failure. Durable dispatch or attempt recovery remains available."""


@dataclass(frozen=True)
class _ParseSource:
    requested_by: UUID
    version_id: UUID
    delimiter: CsvDelimiter
    dataset: DatasetSource


@dataclass(frozen=True)
class _ParseOutcome:
    error: JobErrorCode | None = None
    rows: int | None = None
    columns: int | None = None


def _resolve_organization(engine: Engine, job_id: UUID) -> UUID | None:
    with engine.connect() as connection:
        connection.execute(text("SET LOCAL statement_timeout = '10s'"))
        return connection.scalar(
            text("SELECT app.resolve_job_organization(:job_id)"), {"job_id": job_id}
        )


@contextmanager
def _locked_transaction(engine: Engine, org: UUID) -> Iterator[Connection]:
    with tenant_transaction(engine, org) as connection:
        connection.execute(text("SET LOCAL lock_timeout = '3s'"))
        connection.execute(text("SET LOCAL statement_timeout = '10s'"))
        connection.execute(text("SET LOCAL idle_in_transaction_session_timeout = '12s'"))
        # Access writers lock the organization first, before any job row is locked.
        if not lock_access_read(connection, org):
            raise ParseJobError("Parse job authorization is temporarily unavailable")
        yield connection


def _authorized_source(connection: Connection, org: UUID, job_id: UUID) -> _ParseSource:
    job = connection.execute(
        select(
            Job.requested_by,
            Job.dataset_version_id,
            Job.branch_id,
            Job.delimiter,
            Branch.status,
        )
        .select_from(Job)
        .join(
            Branch,
            and_(Branch.organization_id == Job.organization_id, Branch.id == Job.branch_id),
        )
        .where(Job.organization_id == org, Job.id == job_id, Job.kind == "parse_file")
    ).one_or_none()
    if job is None or job.status != "active":
        raise AccessDenied()
    access = current_access(connection, org, job.requested_by)
    try:
        source = dataset_source_for(
            connection, access, job.dataset_version_id, branch_id=job.branch_id
        )
    except DatasetSourceError:
        raise AccessDenied() from None
    return _ParseSource(
        job.requested_by, job.dataset_version_id, cast(CsvDelimiter, job.delimiter), source
    )


def _finish(connection: Connection, job_id: UUID, attempt_id: UUID, outcome: _ParseOutcome) -> None:
    # PostgreSQL ignores an expired or superseded attempt.
    connection.scalar(
        text(
            "SELECT app.finish_parse_job(:job_id,:attempt_id,:error,:parsed_rows,:parsed_columns)"
        ),
        {
            "job_id": job_id,
            "attempt_id": attempt_id,
            "error": outcome.error,
            "parsed_rows": outcome.rows,
            "parsed_columns": outcome.columns,
        },
    )


def _claim(engine: Engine, org: UUID, job_id: UUID) -> tuple[UUID, _ParseSource] | None:
    with _locked_transaction(engine, org) as connection:
        attempt_id = connection.scalar(
            text("SELECT app.claim_parse_job(:job_id)"), {"job_id": job_id}
        )
        if attempt_id is None:
            return None
        try:
            source = _authorized_source(connection, org, job_id)
        except AccessDenied:
            _finish(connection, job_id, attempt_id, _ParseOutcome(error="ACCESS_DENIED"))
            return None
        return attempt_id, source


def _parse(
    store: S3ObjectStore, source: _ParseSource, *, max_rows: int, max_columns: int
) -> _ParseOutcome:
    try:
        result = read_verified_csv(
            store,
            source.dataset,
            source.delimiter,
            include_rows=False,
            max_rows=max_rows,
            max_columns=max_columns,
        )
    except DatasetSourceError as error:
        return _ParseOutcome(error=_SOURCE_ERROR_CODES.get(error.code, "INTERNAL_ERROR"))
    return _ParseOutcome(rows=result.row_count, columns=len(result.columns))


def process_parse_job(engine: Engine, store: S3ObjectStore, job_id: UUID) -> None:
    """Claim, parse outside a transaction, and reauthorize before recording the outcome."""
    scoped = engine.execution_options(isolation_level="READ COMMITTED")
    try:
        org = _resolve_organization(scoped, job_id)
        if org is None:
            return
        settings = load_settings()
        claimed = _claim(scoped, org, job_id)
        if claimed is None:
            return
        attempt_id, source = claimed
        outcome = _parse(
            store,
            source,
            max_rows=settings.csv_preview_max_rows,
            max_columns=settings.csv_preview_max_columns,
        )
        with _locked_transaction(scoped, org) as connection:
            try:
                current = _authorized_source(connection, org, job_id)
            except AccessDenied:
                outcome = _ParseOutcome(error="ACCESS_DENIED")
            else:
                if current != source:
                    outcome = _ParseOutcome(error="DATASET_SOURCE_MISMATCH")
            _finish(connection, job_id, attempt_id, outcome)
    except SQLAlchemyError, AccessControlError:
        raise ParseJobError("Parse job database operation is temporarily unavailable") from None
