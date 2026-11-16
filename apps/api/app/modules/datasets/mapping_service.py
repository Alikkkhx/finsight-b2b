"""Write immutable mapping revisions for a verified CSV source."""

from hashlib import sha256
from threading import BoundedSemaphore

from pydantic import ValidationError
from sqlalchemy import func, insert, select, text
from sqlalchemy.exc import SQLAlchemyError

from app.modules.audit.schemas import AuditEvent
from app.modules.audit.service import AuditWriteError, record_success
from app.modules.branches.models import Branch
from app.modules.datasets.dataset_source import (
    DatasetSource,
    DatasetSourceError,
    DatasetSourceRef,
    dataset_file_slot,
    dataset_source_access,
    read_verified_csv,
    source_mismatch,
)
from app.modules.datasets.mapping_models import DatasetMapping
from app.modules.datasets.mapping_schemas import (
    MAPPING_KIND,
    MAPPING_SCHEMA_VERSION,
    MappingRequest,
    MappingResponse,
    canonical_mapping,
    mapping_checksum,
)
from app.storage.adapter import S3ObjectStore, StorageError

_FIELDS = (
    DatasetMapping.id,
    DatasetMapping.ordinal,
    DatasetMapping.schema_version,
    DatasetMapping.checksum,
    DatasetMapping.delimiter,
    DatasetMapping.columns,
)
_EDITABLE_STATES = {"uploaded", "mapping_required", "mapped"}


def _unavailable():
    return DatasetSourceError(
        503, "MAPPING_UNAVAILABLE", "Column mapping is temporarily unavailable."
    )


def _scope(context, source: DatasetSource, ref: DatasetSourceRef):
    return (
        DatasetMapping.organization_id == context.access.organization_id,
        DatasetMapping.branch_id == source.branch_id,
        DatasetMapping.dataset_version_id == ref.version_id,
    )


def _response(ref: DatasetSourceRef, row) -> MappingResponse:
    return MappingResponse(
        dataset_id=ref.dataset_id,
        dataset_version_id=ref.version_id,
        mapping_id=row["id"],
        mapping_version=row["ordinal"],
        schema_version=row["schema_version"],
        checksum=row["checksum"],
        delimiter=row["delimiter"],
        columns=row["columns"],
    )


def _existing_revision(connection, scope, expected, checksum):
    # The expected revision can be a no-op. Its successor can be a retried write.
    candidates = (1,) if expected is None else (expected, expected + 1)
    return (
        connection.execute(
            select(*_FIELDS)
            .where(
                *scope,
                DatasetMapping.ordinal.in_(candidates),
                DatasetMapping.checksum == checksum,
            )
            .order_by(DatasetMapping.ordinal)
            .limit(1)
        )
        .mappings()
        .one_or_none()
    )


def _check_write(context, source: DatasetSource, scope, expected) -> None:
    connection = context.connection
    if (
        source.state not in _EDITABLE_STATES
        or connection.scalar(
            select(Branch.status).where(
                Branch.organization_id == context.access.organization_id,
                Branch.id == source.branch_id,
            )
        )
        != "active"
    ):
        raise DatasetSourceError(
            409, "MAPPING_STATE_CONFLICT", "This source cannot accept a new mapping."
        )
    head = connection.scalar(select(func.max(DatasetMapping.ordinal)).where(*scope))
    if head != expected:
        raise DatasetSourceError(
            409, "MAPPING_VERSION_CONFLICT", "The expected mapping revision is stale."
        )


def _save(context, source: DatasetSource, ref: DatasetSourceRef, command: MappingRequest, checksum):
    connection, access = context.connection, context.access
    # A separate lock namespace serializes edits of the same dataset version.
    lock_key = int.from_bytes(
        sha256(b"dataset.mapping:" + ref.version_id.bytes).digest()[:8], "big", signed=True
    )
    connection.execute(
        text("SELECT pg_advisory_xact_lock(CAST(:key AS bigint))"), {"key": lock_key}
    )
    scope = _scope(context, source, ref)
    expected = command.expected_mapping_version
    existing = _existing_revision(connection, scope, expected, checksum)
    if existing is not None:
        return _response(ref, existing)
    _check_write(context, source, scope, expected)
    row = (
        connection.execute(
            insert(DatasetMapping.__table__)
            .values(
                organization_id=access.organization_id,
                branch_id=source.branch_id,
                dataset_version_id=ref.version_id,
                created_by=access.user_id,
                ordinal=(expected or 0) + 1,
                schema_version=source.schema_version,
                checksum=checksum,
                delimiter=command.delimiter,
                columns=canonical_mapping(command),
            )
            .returning(*_FIELDS)
        )
        .mappings()
        .one()
    )
    record_success(
        connection,
        AuditEvent(
            organization_id=access.organization_id,
            actor_kind="user",
            actor_id=access.user_id,
            branch_id=source.branch_id,
            action="dataset.map",
            resource_type="dataset_mapping",
            resource_id=row["id"],
            outcome="succeeded",
            request_id=ref.request_id,
        ),
    )
    return _response(ref, row)


def save_mapping(
    engine,
    token,
    codec,
    store: S3ObjectStore,
    ref: DatasetSourceRef,
    command: MappingRequest,
    slots: BoundedSemaphore,
    *,
    max_rows: int,
    max_columns: int,
) -> MappingResponse:
    try:
        with dataset_source_access(engine, token, codec, ref) as (context, source):
            if (source.kind, source.schema_version) != (MAPPING_KIND, MAPPING_SCHEMA_VERSION):
                raise DatasetSourceError(
                    422,
                    "UNSUPPORTED_MAPPING_SCHEMA",
                    "Column mapping is unavailable for this schema.",
                )
            checksum = mapping_checksum(command, schema_version=source.schema_version)
            scope = _scope(context, source, ref)
            expected = command.expected_mapping_version
            existing = _existing_revision(context.connection, scope, expected, checksum)
            if existing is not None:
                return _response(ref, existing)
            _check_write(context, source, scope, expected)
        with dataset_file_slot(slots):
            try:
                structure = read_verified_csv(
                    store,
                    source,
                    command.delimiter,
                    include_rows=False,
                    max_rows=max_rows,
                    max_columns=max_columns,
                )
            except DatasetSourceError:
                with dataset_source_access(engine, token, codec, ref) as (_, current_source):
                    if current_source != source:
                        raise source_mismatch() from None
                    raise
            with dataset_source_access(engine, token, codec, ref) as (context, current_source):
                if current_source != source:
                    raise source_mismatch()
                if not {column.source_column for column in command.columns}.issubset(
                    structure.columns
                ):
                    raise DatasetSourceError(
                        422,
                        "MAPPING_SOURCE_COLUMN_MISSING",
                        "A selected column is absent from the original.",
                    )
                return _save(context, current_source, ref, command, checksum)
    except DatasetSourceError as error:
        if error.code == "SOURCE_TIMEOUT":
            raise DatasetSourceError(
                503, "MAPPING_TIMEOUT", "Column mapping exceeded its processing deadline."
            ) from None
        if error.code == "SOURCE_UNAVAILABLE":
            raise _unavailable() from None
        raise
    except SQLAlchemyError, StorageError, AuditWriteError, ValidationError:
        raise _unavailable() from None


def read_mapping_revision(context, source: DatasetSource, ref: DatasetSourceRef, ordinal: int):
    row = (
        context.connection.execute(
            select(*_FIELDS).where(*_scope(context, source, ref), DatasetMapping.ordinal == ordinal)
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise DatasetSourceError(404, "NOT_FOUND", "Resource not found.")
    return _response(ref, row)


def get_mapping(engine, token, codec, ref: DatasetSourceRef, ordinal: int) -> MappingResponse:
    try:
        with dataset_source_access(engine, token, codec, ref) as (context, source):
            return read_mapping_revision(context, source, ref, ordinal)
    except SQLAlchemyError, StorageError, AuditWriteError, ValidationError:
        raise _unavailable() from None
