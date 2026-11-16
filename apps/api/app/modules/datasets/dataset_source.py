"""Scope a source version and read its verified CSV under bounded file I/O."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from tempfile import TemporaryFile
from threading import BoundedSemaphore
from time import monotonic
from typing import BinaryIO
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.engine import Connection

from app.modules.auth.access.policy import EffectiveAccess
from app.modules.auth.sessions.service import authenticated_transaction
from app.modules.datasets.audit import record_dataset_denial
from app.modules.datasets.csv_preview import (
    CSV_DELIMITER_CHARS,
    CsvDelimiter,
    CsvPreview,
    CsvPreviewError,
    read_csv_preview,
)
from app.modules.datasets.models import Dataset, DatasetVersion
from app.storage.adapter import ObjectInfo, ObjectKey, S3ObjectStore, StorageCode, StorageError

_FILE_SECONDS = 12


class DatasetSourceError(RuntimeError):
    def __init__(self, status: int, code: str, message: str, *, row: int | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.row = row


@dataclass(frozen=True)
class DatasetSourceRef:
    dataset_id: UUID
    version_id: UUID
    request_id: UUID


@dataclass(frozen=True)
class DatasetSource:
    branch_id: UUID
    key: ObjectKey = field(repr=False)
    expected: ObjectInfo
    kind: str
    schema_version: int
    state: str = field(compare=False)


def source_mismatch() -> DatasetSourceError:
    return DatasetSourceError(
        409, "DATASET_SOURCE_MISMATCH", "The original file failed verification."
    )


def dataset_source_for(
    connection: Connection,
    access: EffectiveAccess,
    version_id: UUID,
    *,
    dataset_id: UUID | None = None,
    branch_id: UUID | None = None,
) -> DatasetSource:
    """Resolve a version under the caller's fresh, transaction-bound access."""
    if "data:import" not in access.permissions:
        raise DatasetSourceError(403, "FORBIDDEN", "Access denied.")
    query = (
        select(
            DatasetVersion.branch_id,
            DatasetVersion.storage_key,
            DatasetVersion.size,
            DatasetVersion.checksum,
            Dataset.kind,
            DatasetVersion.schema_version,
            DatasetVersion.state,
        )
        .join(
            Dataset,
            and_(
                Dataset.id == DatasetVersion.dataset_id,
                Dataset.organization_id == DatasetVersion.organization_id,
                Dataset.branch_id == DatasetVersion.branch_id,
            ),
        )
        .where(
            DatasetVersion.organization_id == access.organization_id,
            DatasetVersion.id == version_id,
        )
    )
    if dataset_id is not None:
        query = query.where(DatasetVersion.dataset_id == dataset_id)
    if branch_id is not None:
        query = query.where(DatasetVersion.branch_id == branch_id)
    version = connection.execute(query).one_or_none()
    if version is None or not access.allows("data:import", (version.branch_id,)):
        raise DatasetSourceError(404, "NOT_FOUND", "Resource not found.")
    return DatasetSource(
        version.branch_id,
        ObjectKey(version.storage_key),
        ObjectInfo(version.size, version.checksum, "text/csv"),
        version.kind,
        version.schema_version,
        version.state,
    )


@contextmanager
def dataset_source_access(engine, token, codec, ref: DatasetSourceRef):
    access = None
    try:
        with authenticated_transaction(engine, token, codec) as context:
            access = context.access
            yield (
                context,
                dataset_source_for(
                    context.connection, access, ref.version_id, dataset_id=ref.dataset_id
                ),
            )
    except DatasetSourceError as error:
        if access is not None and error.status in (403, 404):
            record_dataset_denial(engine, access, ref.request_id)
        raise


@contextmanager
def dataset_file_slot(slots: BoundedSemaphore):
    if not slots.acquire(blocking=False):
        raise DatasetSourceError(429, "RATE_LIMITED", "The file processing slot is busy.")
    try:
        yield
    finally:
        slots.release()


@contextmanager
def verified_csv_original(
    store: S3ObjectStore, source: DatasetSource
) -> Iterator[tuple[BinaryIO, float]]:
    deadline = monotonic() + _FILE_SECONDS
    try:
        with TemporaryFile(mode="w+b") as original:
            if store.get(source.key, original, deadline=deadline) != source.expected:
                raise source_mismatch()
            original.seek(0)
            yield original, deadline
    except CsvPreviewError as error:
        if error.code == "PREVIEW_TIMEOUT":
            raise DatasetSourceError(
                503, "SOURCE_TIMEOUT", "CSV processing exceeded its deadline."
            ) from None
        message = (
            "CSV structure exceeds a preview limit."
            if error.code == "CSV_LIMIT_EXCEEDED"
            else "The CSV structure is invalid."
        )
        raise DatasetSourceError(422, error.code, message, row=error.row) from None
    except StorageError as error:
        if error.code in (StorageCode.INTEGRITY, StorageCode.TOO_LARGE):
            raise source_mismatch() from None
        if error.code == StorageCode.TIMEOUT:
            raise DatasetSourceError(
                503, "SOURCE_TIMEOUT", "CSV processing exceeded its deadline."
            ) from None
        raise DatasetSourceError(
            503, "SOURCE_UNAVAILABLE", "The original file is temporarily unavailable."
        ) from None
    except OSError:
        raise DatasetSourceError(
            503, "SOURCE_UNAVAILABLE", "The original file is temporarily unavailable."
        ) from None


def read_verified_csv(
    store: S3ObjectStore,
    source: DatasetSource,
    delimiter: CsvDelimiter,
    *,
    include_rows: bool,
    max_rows: int,
    max_columns: int,
) -> CsvPreview:
    with verified_csv_original(store, source) as (original, deadline):
        return read_csv_preview(
            original,
            CSV_DELIMITER_CHARS[delimiter],
            include_rows=include_rows,
            max_rows=max_rows,
            max_columns=max_columns,
            deadline=deadline,
        )
