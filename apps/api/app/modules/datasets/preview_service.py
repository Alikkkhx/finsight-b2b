"""Build a bounded CSV preview from a verified, authorized dataset version."""

from threading import BoundedSemaphore
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import SQLAlchemyError

from app.modules.audit.schemas import AuditEvent
from app.modules.audit.service import AuditWriteError, record_success
from app.modules.datasets.csv_preview import (
    MAX_COLUMNS,
    MAX_PREVIEW_CELL_CHARS,
    MAX_ROWS,
    SAMPLE_ROWS,
    CsvDelimiter,
)
from app.modules.datasets.dataset_source import (
    DatasetSourceError,
    DatasetSourceRef,
    dataset_file_slot,
    dataset_source_access,
    read_verified_csv,
    source_mismatch,
)
from app.storage.adapter import S3ObjectStore, StorageError

CellText = Annotated[str, Field(max_length=MAX_PREVIEW_CELL_CHARS)]
PreviewRow = Annotated[tuple[CellText, ...], Field(max_length=MAX_COLUMNS)]
PreviewRows = Annotated[tuple[PreviewRow, ...], Field(max_length=SAMPLE_ROWS)]


class PreviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    dataset_id: UUID
    dataset_version_id: UUID
    delimiter: CsvDelimiter
    columns: tuple[CellText, ...] = Field(min_length=1, max_length=MAX_COLUMNS, repr=False)
    row_count: int = Field(ge=0, le=MAX_ROWS)
    rows: PreviewRows | None = Field(repr=False)
    cells_truncated: bool


def _unavailable():
    return DatasetSourceError(
        503, "PREVIEW_UNAVAILABLE", "File preview is temporarily unavailable."
    )


def preview_dataset(
    engine,
    token,
    codec,
    store: S3ObjectStore,
    ref: DatasetSourceRef,
    delimiter: CsvDelimiter,
    slots: BoundedSemaphore,
    *,
    max_rows: int,
    max_columns: int,
) -> PreviewResponse:
    try:
        with dataset_source_access(engine, token, codec, ref) as (context, source):
            include_rows = context.access.allows("customer_evidence:read", (source.branch_id,))
        with dataset_file_slot(slots):
            try:
                result = read_verified_csv(
                    store,
                    source,
                    delimiter,
                    include_rows=include_rows,
                    max_rows=max_rows,
                    max_columns=max_columns,
                )
            except DatasetSourceError:
                # A parse error or checksum failure also reveals information about the file.
                with dataset_source_access(engine, token, codec, ref) as (_, current_source):
                    if current_source != source:
                        raise source_mismatch() from None
                    raise
            with dataset_source_access(engine, token, codec, ref) as (context, current_source):
                if current_source != source:
                    raise source_mismatch()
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
                        resource_id=ref.version_id,
                        outcome="succeeded",
                        request_id=ref.request_id,
                    ),
                )
                return PreviewResponse(
                    dataset_id=ref.dataset_id,
                    dataset_version_id=ref.version_id,
                    delimiter=delimiter,
                    columns=result.columns,
                    row_count=result.row_count,
                    rows=result.rows if visible else None,
                    cells_truncated=visible and result.cells_truncated,
                )
    except DatasetSourceError as error:
        if error.code == "SOURCE_TIMEOUT":
            raise DatasetSourceError(
                503, "PREVIEW_TIMEOUT", "File preview exceeded its processing deadline."
            ) from None
        if error.code == "SOURCE_UNAVAILABLE":
            raise _unavailable() from None
        raise
    except SQLAlchemyError, StorageError, AuditWriteError:
        raise _unavailable() from None
