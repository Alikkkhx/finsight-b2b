"""Build a bounded CSV preview from a verified, authorized dataset version."""

from contextlib import contextmanager
from dataclasses import dataclass, field
from tempfile import TemporaryFile
from threading import BoundedSemaphore
from time import monotonic
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.modules.audit.schemas import AuditEvent
from app.modules.audit.service import AuditWriteError, record_success
from app.modules.auth.sessions.service import authenticated_transaction
from app.modules.datasets.audit import record_dataset_denial
from app.modules.datasets.csv_preview import (
    MAX_COLUMNS,
    MAX_PREVIEW_CELL_CHARS,
    MAX_ROWS,
    SAMPLE_ROWS,
    CsvPreview,
    CsvPreviewError,
    read_csv_preview,
)
from app.modules.datasets.models import DatasetVersion
from app.storage.adapter import ObjectInfo, ObjectKey, S3ObjectStore, StorageCode, StorageError

PreviewDelimiter = Literal["comma", "semicolon", "tab"]
CellText = Annotated[str, Field(max_length=MAX_PREVIEW_CELL_CHARS)]
PreviewRow = Annotated[tuple[CellText, ...], Field(max_length=MAX_COLUMNS)]
PreviewRows = Annotated[tuple[PreviewRow, ...], Field(max_length=SAMPLE_ROWS)]
_DELIMITERS = {"comma": ",", "semicolon": ";", "tab": "\t"}
_PREVIEW_SECONDS = 12


class PreviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    dataset_id: UUID
    dataset_version_id: UUID
    delimiter: PreviewDelimiter
    columns: tuple[CellText, ...] = Field(min_length=1, max_length=MAX_COLUMNS, repr=False)
    row_count: int = Field(ge=0, le=MAX_ROWS)
    rows: PreviewRows | None = Field(repr=False)
    cells_truncated: bool


class PreviewError(RuntimeError):
    def __init__(self, status: int, code: str, message: str, *, row: int | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.row = row


@dataclass(frozen=True)
class PreviewRequest:
    dataset_id: UUID
    version_id: UUID
    delimiter: PreviewDelimiter
    request_id: UUID


@dataclass(frozen=True)
class PreviewSource:
    branch_id: UUID
    key: ObjectKey = field(repr=False)
    expected: ObjectInfo


def _source_mismatch():
    return PreviewError(409, "DATASET_SOURCE_MISMATCH", "The original file failed verification.")


def _unavailable():
    return PreviewError(503, "PREVIEW_UNAVAILABLE", "File preview is temporarily unavailable.")


def _timed_out():
    return PreviewError(503, "PREVIEW_TIMEOUT", "File preview exceeded its processing deadline.")


def _source_for(context, request: PreviewRequest) -> PreviewSource:
    access = context.access
    if "data:import" not in access.permissions:
        raise PreviewError(403, "FORBIDDEN", "Access denied.")
    version = context.connection.execute(
        select(
            DatasetVersion.branch_id,
            DatasetVersion.storage_key,
            DatasetVersion.size,
            DatasetVersion.checksum,
        ).where(
            DatasetVersion.organization_id == access.organization_id,
            DatasetVersion.dataset_id == request.dataset_id,
            DatasetVersion.id == request.version_id,
        )
    ).one_or_none()
    if version is None or not access.allows("data:import", (version.branch_id,)):
        raise PreviewError(404, "NOT_FOUND", "Resource not found.")
    return PreviewSource(
        version.branch_id,
        ObjectKey(version.storage_key),
        ObjectInfo(version.size, version.checksum, "text/csv"),
    )


@contextmanager
def _preview_access(engine, token, codec, request: PreviewRequest):
    access = None
    try:
        with authenticated_transaction(engine, token, codec) as context:
            access = context.access
            yield context, _source_for(context, request)
    except PreviewError as error:
        if access is not None and error.status in (403, 404):
            record_dataset_denial(engine, access, request.request_id)
        raise


def _read_preview(
    store: S3ObjectStore,
    source: PreviewSource,
    delimiter: PreviewDelimiter,
    *,
    include_rows: bool,
    max_rows: int,
    max_columns: int,
) -> CsvPreview:
    deadline = monotonic() + _PREVIEW_SECONDS
    try:
        with TemporaryFile(mode="w+b") as original:
            if store.get(source.key, original, deadline=deadline) != source.expected:
                raise _source_mismatch()
            original.seek(0)
            return read_csv_preview(
                original,
                _DELIMITERS[delimiter],
                include_rows=include_rows,
                max_rows=max_rows,
                max_columns=max_columns,
                deadline=deadline,
            )
    except CsvPreviewError as error:
        if error.code == "PREVIEW_TIMEOUT":
            raise _timed_out() from None
        message = (
            "CSV structure exceeds a preview limit."
            if error.code == "CSV_LIMIT_EXCEEDED"
            else "The CSV structure is invalid."
        )
        raise PreviewError(422, error.code, message, row=error.row) from None
    except StorageError as error:
        if error.code in (StorageCode.INTEGRITY, StorageCode.TOO_LARGE):
            raise _source_mismatch() from None
        if error.code == StorageCode.TIMEOUT:
            raise _timed_out() from None
        raise _unavailable() from None
    except OSError:
        raise _unavailable() from None


def preview_dataset(
    engine,
    token,
    codec,
    store: S3ObjectStore,
    request: PreviewRequest,
    slots: BoundedSemaphore,
    *,
    max_rows: int,
    max_columns: int,
) -> PreviewResponse:
    try:
        with _preview_access(engine, token, codec, request) as (context, source):
            include_rows = context.access.allows("customer_evidence:read", (source.branch_id,))
        if not slots.acquire(blocking=False):
            raise PreviewError(429, "RATE_LIMITED", "The file processing slot is busy.")
        try:
            try:
                result = _read_preview(
                    store,
                    source,
                    request.delimiter,
                    include_rows=include_rows,
                    max_rows=max_rows,
                    max_columns=max_columns,
                )
            except PreviewError:
                # A parse error or checksum failure also reveals information about the file.
                with _preview_access(engine, token, codec, request) as (_, current_source):
                    if current_source != source:
                        raise _source_mismatch() from None
                    raise
            with _preview_access(engine, token, codec, request) as (context, current_source):
                if current_source != source:
                    raise _source_mismatch()
                access = context.access
                visible = include_rows and access.allows(
                    "customer_evidence:read", (source.branch_id,)
                )
                record_success(
                    context.connection,
                    AuditEvent(
                        organization_id=access.organization_id,
                        actor_kind="user",
                        actor_id=access.user_id,
                        branch_id=source.branch_id,
                        action="dataset.preview",
                        resource_type="dataset_version",
                        resource_id=request.version_id,
                        outcome="succeeded",
                        request_id=request.request_id,
                    ),
                )
                return PreviewResponse(
                    dataset_id=request.dataset_id,
                    dataset_version_id=request.version_id,
                    delimiter=request.delimiter,
                    columns=result.columns,
                    row_count=result.row_count,
                    rows=result.rows if visible else None,
                    cells_truncated=visible and result.cells_truncated,
                )
        finally:
            slots.release()
    except SQLAlchemyError, StorageError, AuditWriteError:
        raise _unavailable() from None
