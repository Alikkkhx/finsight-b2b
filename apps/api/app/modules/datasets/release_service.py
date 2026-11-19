"""Create and read a version-bound draft in an authenticated transaction."""

from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from uuid import UUID

from pydantic import SecretStr
from sqlalchemy import Engine, and_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.modules.audit.schemas import AuditEvent
from app.modules.audit.service import AuditWriteError, record_success
from app.modules.auth.sessions.schemas import AuthenticatedContext
from app.modules.auth.sessions.service import authenticated_transaction
from app.modules.auth.sessions.tokens import TokenCodec
from app.modules.branches.models import Branch
from app.modules.datasets.audit import record_dataset_denial
from app.modules.datasets.dataset_source import DatasetSourceError, dataset_source_for
from app.modules.datasets.import_models import ImportRun
from app.modules.datasets.publication_models import ReleasePublication
from app.modules.datasets.reconciliation_schemas import ReferenceFile
from app.modules.datasets.release_models import DataRelease
from app.modules.datasets.release_schemas import (
    DataReleaseResponse,
    DraftDisbursements,
    DraftReleaseRequest,
    DraftReleaseResponse,
)

_RELEASE_WITH_IMPORT = select(
    DataRelease, ImportRun.dataset_version_id, ImportRun.mapping_version
).join(
    ImportRun,
    and_(
        ImportRun.organization_id == DataRelease.organization_id,
        ImportRun.branch_id == DataRelease.branch_id,
        ImportRun.id == DataRelease.disbursement_import_id,
    ),
)


def _not_found() -> DatasetSourceError:
    return DatasetSourceError(404, "NOT_FOUND", "Resource not found.")


def _unavailable() -> DatasetSourceError:
    return DatasetSourceError(503, "RELEASE_UNAVAILABLE", "Release storage is unavailable.")


def _require_branch(context: AuthenticatedContext, branch_id: UUID) -> None:
    if not context.access.allows("data:import", (branch_id,)):
        raise _not_found()


@contextmanager
def release_request(
    engine: Engine, token: SecretStr, codec: TokenCodec, request_id: UUID
) -> Iterator[AuthenticatedContext]:
    access = None
    try:
        try:
            with authenticated_transaction(engine, token, codec) as context:
                access = context.access
                if "data:import" not in access.permissions:
                    raise DatasetSourceError(403, "FORBIDDEN", "Access denied.")
                yield context
        except DatasetSourceError as error:
            if access is not None and error.status in (403, 404):
                record_dataset_denial(engine, access, request_id)
            raise
    except SQLAlchemyError, AuditWriteError:
        raise _unavailable() from None


def read_draft_release(context: AuthenticatedContext, release_id: UUID) -> DraftReleaseResponse:
    # The HTTP adapter supplies a Connection rather than an ORM session.
    row = context.connection.execute(
        _RELEASE_WITH_IMPORT.where(
            DataRelease.organization_id == context.access.organization_id,
            DataRelease.id == release_id,
        )
    ).one_or_none()
    if row is None:
        raise _not_found()
    _require_branch(context, row.branch_id)
    return DraftReleaseResponse(
        release_id=row.id,
        branch_id=row.branch_id,
        coverage_start=row.coverage_start,
        as_of=row.as_of,
        disbursements=DraftDisbursements(
            import_id=row.disbursement_import_id,
            dataset_version_id=row.dataset_version_id,
            mapping_version=row.mapping_version,
        ),
        applications=ReferenceFile(
            dataset_version_id=row.applications_version_id, delimiter=row.applications_delimiter
        ),
        loans=ReferenceFile(dataset_version_id=row.loans_version_id, delimiter=row.loans_delimiter),
        state=row.state,
        created_by=row.created_by,
        created_at=row.created_at,
    )


def _find_replay(context: AuthenticatedContext, key_hash: str, request_hash: str) -> UUID | None:
    lookup = select(DataRelease.id, DataRelease.branch_id, DataRelease.request_hash).where(
        DataRelease.organization_id == context.access.organization_id,
        DataRelease.created_by == context.access.user_id,
        DataRelease.idempotency_key_hash == key_hash,
    )
    row = context.connection.execute(lookup).one_or_none()
    if row is None:
        return None
    _require_branch(context, row.branch_id)
    if row.request_hash != request_hash:
        raise DatasetSourceError(
            409, "IDEMPOTENCY_CONFLICT", "This idempotency key was used for a different request."
        )
    return row.id


def read_release_status(context: AuthenticatedContext, release_id: UUID) -> DataReleaseResponse:
    """Expose lifecycle state without changing the original draft/validation snapshot."""
    draft = read_draft_release(context, release_id)
    published = context.connection.scalar(
        select(ReleasePublication.release_id).where(
            ReleasePublication.organization_id == context.access.organization_id,
            ReleasePublication.release_id == release_id,
        )
    )
    return DataReleaseResponse.model_validate(
        draft.model_dump() | {"state": "published" if published else "draft"}
    )


def _check_inputs(context: AuthenticatedContext, command: DraftReleaseRequest) -> None:
    scope = {"organization_id": context.access.organization_id, "branch_id": command.branch_id}
    branch = context.connection.scalar(
        select(Branch.status).filter_by(
            organization_id=scope["organization_id"], id=command.branch_id
        )
    )
    if branch != "active":
        raise DatasetSourceError(409, "RELEASE_BRANCH_INACTIVE", "The branch cannot accept drafts.")
    if (
        context.connection.scalar(
            select(ImportRun.id).filter_by(**scope, id=command.disbursement_import_id)
        )
        is None
    ):
        raise _not_found()
    for kind, reference in (("applications", command.applications), ("loans", command.loans)):
        source = dataset_source_for(
            context.connection,
            context.access,
            reference.dataset_version_id,
            branch_id=command.branch_id,
        )
        if (source.kind, source.schema_version) != (kind, 1):
            raise DatasetSourceError(
                422, "RELEASE_INPUT_SCHEMA_MISMATCH", "Wrong release input schema."
            )


def create_draft_release(
    context: AuthenticatedContext, command: DraftReleaseRequest, key: str, request_id: UUID
) -> DraftReleaseResponse:
    _require_branch(context, command.branch_id)
    key_hash = sha256(key.encode("ascii")).hexdigest()
    request_hash = sha256(command.model_dump_json().encode("utf-8")).hexdigest()
    replay = _find_replay(context, key_hash, request_hash)
    if replay is not None:
        return read_draft_release(context, replay)

    _check_inputs(context, command)
    release_id = context.connection.scalar(
        insert(DataRelease)
        .values(
            organization_id=context.access.organization_id,
            branch_id=command.branch_id,
            created_by=context.access.user_id,
            coverage_start=command.coverage_start,
            as_of=command.as_of,
            disbursement_import_id=command.disbursement_import_id,
            applications_version_id=command.applications.dataset_version_id,
            applications_delimiter=command.applications.delimiter,
            loans_version_id=command.loans.dataset_version_id,
            loans_delimiter=command.loans.delimiter,
            idempotency_key_hash=key_hash,
            request_hash=request_hash,
        )
        .on_conflict_do_nothing(constraint="uq_data_releases_request")
        .returning(DataRelease.id)
    )
    if release_id is None:
        replay = _find_replay(context, key_hash, request_hash)
        if replay is None:
            raise _unavailable()
        return read_draft_release(context, replay)

    record_success(
        context.connection,
        AuditEvent(
            organization_id=context.access.organization_id,
            branch_id=command.branch_id,
            actor_kind="user",
            actor_id=context.access.user_id,
            action="release.create",
            resource_type="data_release",
            resource_id=release_id,
            outcome="succeeded",
            request_id=request_id,
        ),
    )
    return read_draft_release(context, release_id)
