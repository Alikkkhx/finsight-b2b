"""Authorize, store and register a CSV original with durable retry state."""

import json
from contextlib import contextmanager
from hashlib import sha256
from typing import BinaryIO
from uuid import UUID, uuid4

from sqlalchemy import func, insert, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError

from app.modules.audit.schemas import AuditEvent
from app.modules.audit.service import AuditWriteError, record_success
from app.modules.auth.sessions.schemas import AuthenticatedContext
from app.modules.auth.sessions.service import authenticated_transaction
from app.modules.branches.models import Branch
from app.modules.datasets.audit import record_dataset_denial
from app.modules.datasets.models import Dataset, DatasetVersion
from app.modules.datasets.upload_models import DatasetUpload
from app.modules.datasets.upload_schemas import UploadCommand, UploadResponse
from app.modules.jobs.enqueue import JobQueueError, enqueue_parse_job
from app.modules.jobs.schemas import ParseJobRequest
from app.storage.adapter import ObjectInfo, ObjectKey, S3ObjectStore, StorageCode, StorageError


class UploadError(RuntimeError):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _unavailable():
    return UploadError(503, "UPLOAD_UNAVAILABLE", "File upload is temporarily unavailable.")


def _check_scope(context: AuthenticatedContext, command: UploadCommand) -> None:
    access = context.access
    if "data:import" not in access.permissions:
        raise UploadError(403, "FORBIDDEN", "Access denied.")
    if not access.allows("data:import", (command.branch_id,)) or not context.connection.scalar(
        select(Branch.id).where(
            Branch.organization_id == access.organization_id,
            Branch.id == command.branch_id,
            Branch.status == "active",
        )
    ):
        raise UploadError(404, "NOT_FOUND", "Resource not found.")
    if command.dataset_id is not None and not context.connection.scalar(
        select(Dataset.id).where(
            Dataset.organization_id == access.organization_id,
            Dataset.branch_id == command.branch_id,
            Dataset.kind == command.kind,
            Dataset.id == command.dataset_id,
        )
    ):
        raise UploadError(404, "NOT_FOUND", "Resource not found.")


@contextmanager
def _upload_transaction(engine, access_token, codec, command, request_id):
    access = None
    try:
        with authenticated_transaction(engine, access_token, codec) as context:
            access = context.access
            _check_scope(context, command)
            yield context
    except UploadError as error:
        if access is not None and error.status in (403, 404):
            record_dataset_denial(engine, access, request_id)
        raise


def preflight_upload(engine, access_token, codec, command: UploadCommand, request_id: UUID) -> None:
    try:
        with _upload_transaction(engine, access_token, codec, command, request_id):
            pass
    except SQLAlchemyError, AuditWriteError:
        raise _unavailable() from None


def _fingerprint(command: UploadCommand, size: int, checksum: str, *, legacy=False) -> str:
    # Canonical encoding gives the metadata and exact original bytes one request identity.
    fields = (
        "csv-v1" if legacy else "csv-v2",
        str(command.branch_id),
        command.kind,
        command.file_name,
        str(command.dataset_id) if command.dataset_id is not None else None,
        size,
        checksum,
    )
    if not legacy:
        fields += (command.delimiter,)
    return sha256(json.dumps(fields, separators=(",", ":")).encode()).hexdigest()


def _reservation(context, key_hash):
    return (
        DatasetUpload.organization_id == context.access.organization_id,
        DatasetUpload.actor_id == context.access.user_id,
        DatasetUpload.idempotency_key_hash == key_hash,
    )


def _reserve(context, command, key_hash, fingerprint, legacy_fingerprint):
    org = context.access.organization_id
    connection = context.connection
    connection.execute(
        pg_insert(DatasetUpload.__table__)
        .values(
            organization_id=org,
            actor_id=context.access.user_id,
            idempotency_key_hash=key_hash,
            branch_id=command.branch_id,
            request_hash=fingerprint,
            storage_key=ObjectKey.for_organization(org).value,
        )
        .on_conflict_do_nothing(constraint="pk_dataset_uploads")
    )
    record = connection.execute(
        select(
            DatasetUpload.storage_key, DatasetUpload.request_hash, DatasetUpload.result_version_id
        ).where(*_reservation(context, key_hash))
    ).one()
    if record.request_hash not in (fingerprint, legacy_fingerprint):
        raise UploadError(
            409, "IDEMPOTENCY_CONFLICT", "This idempotency key was used for a different request."
        )
    return ObjectKey(record.storage_key), record.result_version_id


def _store_original(
    store: S3ObjectStore, key: ObjectKey, source: BinaryIO, info: ObjectInfo, *, pending: bool
) -> None:
    if pending:
        source.seek(0)
        try:
            if store.put(key, source, content_type=info.content_type) != info:
                raise _unavailable()
        except StorageError as error:
            if error.code != StorageCode.EXISTS:
                raise
    # Conditional PUT lets retries recover a stored original without overwriting it.
    if store.head(key) != info:
        raise _unavailable()


def _append_version(context, command, key, info):
    connection, org = context.connection, context.access.organization_id
    scope = {"organization_id": org, "branch_id": command.branch_id}
    dataset_id, ordinal = command.dataset_id, 1
    if dataset_id is None:
        dataset_id = connection.scalar(
            insert(Dataset.__table__)
            .values(**scope, kind=command.kind, uploaded_by=context.access.user_id)
            .returning(Dataset.id)
        )
    else:
        # Separate advisory namespace for numbering concurrent uploads to one dataset.
        number_lock = int.from_bytes(
            sha256(b"dataset.ordinal:" + dataset_id.bytes).digest()[:8], "big", signed=True
        )
        connection.execute(
            text("SELECT pg_advisory_xact_lock(CAST(:key AS bigint))"), {"key": number_lock}
        )
        ordinal = connection.scalar(
            select(func.coalesce(func.max(DatasetVersion.ordinal), 0) + 1).where(
                DatasetVersion.organization_id == org,
                DatasetVersion.branch_id == command.branch_id,
                DatasetVersion.dataset_id == dataset_id,
            )
        )
    return connection.scalar(
        insert(DatasetVersion.__table__)
        .values(
            **scope,
            dataset_id=dataset_id,
            ordinal=ordinal,
            schema_version=1,
            checksum=info.sha256,
            storage_key=key.value,
            file_name=command.file_name,
            size=info.size,
        )
        .returning(DatasetVersion.id)
    )


def _finish(context, command, key_hash, key, info, request_id):
    connection, access = context.connection, context.access
    reservation = _reservation(context, key_hash)
    result = connection.execute(
        select(
            DatasetUpload.result_version_id, DatasetUpload.result_job_id, DatasetUpload.storage_key
        )
        .where(*reservation)
        .with_for_update()
    ).one()
    if result.storage_key != key.value:
        raise _unavailable()
    version_id = result.result_version_id
    job_id = result.result_job_id
    if version_id is None:
        version_id = _append_version(context, command, key, info)
        record_success(
            connection,
            AuditEvent(
                organization_id=access.organization_id,
                actor_kind="user",
                actor_id=access.user_id,
                branch_id=command.branch_id,
                action="dataset.upload",
                resource_type="dataset_version",
                resource_id=version_id,
                outcome="succeeded",
                request_id=request_id,
            ),
        )
        try:
            job_id = enqueue_parse_job(
                context,
                ParseJobRequest(
                    job_id=uuid4(),
                    dataset_version_id=version_id,
                    delimiter=command.delimiter,
                    request_id=request_id,
                ),
            )
        except JobQueueError as error:
            if error.code == "JOB_SOURCE_INACTIVE" or error.status == 404:
                raise UploadError(404, "NOT_FOUND", "Resource not found.") from None
            raise _unavailable() from None
        connection.execute(
            update(DatasetUpload)
            .where(*reservation)
            .values(result_version_id=version_id, result_job_id=job_id)
        )
    version = connection.execute(
        select(DatasetVersion.dataset_id, DatasetVersion.ordinal).where(
            DatasetVersion.organization_id == access.organization_id,
            DatasetVersion.branch_id == command.branch_id,
            DatasetVersion.id == version_id,
            DatasetVersion.storage_key == key.value,
            DatasetVersion.checksum == info.sha256,
            DatasetVersion.size == info.size,
        )
    ).one()
    # The replay returns the original upload receipt even after later processing advances state.
    return UploadResponse(
        dataset_id=version.dataset_id,
        dataset_version_id=version_id,
        ordinal=version.ordinal,
        state="uploaded",
        checksum=info.sha256,
        size=info.size,
        job_id=job_id,
        status_url=f"/api/v1/jobs/{job_id}" if job_id is not None else None,
    )


def upload_csv(
    engine,
    access_token,
    codec,
    store: S3ObjectStore,
    command: UploadCommand,
    source: BinaryIO,
    *,
    size: int,
    checksum: str,
    request_id: UUID,
) -> UploadResponse:
    key_hash = sha256(command.idempotency_key.encode("ascii")).hexdigest()
    fingerprint = _fingerprint(command, size, checksum)
    legacy_fingerprint = (
        _fingerprint(command, size, checksum, legacy=True) if command.delimiter == "comma" else None
    )
    info = ObjectInfo(size, checksum, "text/csv")
    try:
        with _upload_transaction(engine, access_token, codec, command, request_id) as context:
            key, previous_result = _reserve(
                context, command, key_hash, fingerprint, legacy_fingerprint
            )
        _store_original(store, key, source, info, pending=previous_result is None)
        with _upload_transaction(engine, access_token, codec, command, request_id) as context:
            return _finish(context, command, key_hash, key, info, request_id)
    except SQLAlchemyError, StorageError, OSError, AuditWriteError:
        raise _unavailable() from None
