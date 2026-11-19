"""Publish exact validated inputs with branch serialization and atomic audit/activation."""

from hashlib import sha256
from uuid import UUID

from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert

from app.modules.audit.schemas import AuditEvent
from app.modules.audit.service import record_success
from app.modules.branches.models import Branch
from app.modules.datasets.dataset_source import DatasetSourceError, dataset_file_slot
from app.modules.datasets.publication_models import BranchReleaseHead, ReleasePublication
from app.modules.datasets.publication_schemas import PublicationResponse
from app.modules.datasets.release_schemas import PublishedReleaseResponse
from app.modules.datasets.release_service import read_draft_release, release_request
from app.modules.datasets.release_validation_models import ReleaseValidation
from app.modules.datasets.release_validation_service import (
    confirm_publication_sources,
    load_publishable_release,
    scan_publication_sources,
)


def _conflict(code, message):
    return DatasetSourceError(409, code, message)


def read_publication(context, release_id: UUID) -> PublicationResponse:
    draft = read_draft_release(context, release_id)
    row = (
        context.connection.execute(
            select(ReleasePublication.__table__).where(
                ReleasePublication.organization_id == context.access.organization_id,
                ReleasePublication.release_id == release_id,
            )
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise DatasetSourceError(404, "NOT_FOUND", "Resource not found.")
    validation_id = context.connection.scalar(
        select(ReleaseValidation.id).where(
            ReleaseValidation.organization_id == context.access.organization_id,
            ReleaseValidation.release_id == release_id,
        )
    )
    return PublicationResponse(
        release=PublishedReleaseResponse.model_validate(
            draft.model_dump() | {"state": "published"}
        ),
        parent_release_id=row["parent_release_id"],
        validation_id=validation_id,
        manifest_hash=row["manifest_hash"],
        published_by=row["published_by"],
        published_at=row["published_at"],
    )


def _head(context, branch_id):
    return context.connection.scalar(
        select(BranchReleaseHead.release_id).where(
            BranchReleaseHead.organization_id == context.access.organization_id,
            BranchReleaseHead.branch_id == branch_id,
        )
    )


def read_active_release(context, branch_id: UUID) -> PublicationResponse:
    if not context.access.allows("data:import", (branch_id,)):
        raise DatasetSourceError(404, "NOT_FOUND", "Resource not found.")
    release_id = _head(context, branch_id)
    if release_id is None:
        raise DatasetSourceError(404, "NOT_FOUND", "Resource not found.")
    return read_publication(context, release_id)


def _replay(context, release_id, key_hash, request_hash):
    row = context.connection.execute(
        select(ReleasePublication.release_id, ReleasePublication.request_hash).where(
            ReleasePublication.organization_id == context.access.organization_id,
            ReleasePublication.published_by == context.access.user_id,
            ReleasePublication.idempotency_key_hash == key_hash,
        )
    ).one_or_none()
    if row is not None:
        # Authorize the requested release before disclosing even a key conflict.
        read_draft_release(context, release_id)
        if row.request_hash != request_hash:
            raise _conflict("IDEMPOTENCY_CONFLICT", "This key belongs to another request.")
        return read_publication(context, row.release_id)
    return None


def _preconditions(context, draft, parent, *, lock=False):
    branch_query = select(Branch.status).where(
        Branch.organization_id == context.access.organization_id,
        Branch.id == draft.branch_id,
    )
    if lock:
        branch_query = branch_query.with_for_update()
    active = context.connection.scalar(branch_query)
    if active != "active":
        raise _conflict("RELEASE_BRANCH_INACTIVE", "The branch is inactive.")
    if (
        context.connection.scalar(
            select(ReleasePublication.release_id).where(
                ReleasePublication.organization_id == context.access.organization_id,
                ReleasePublication.release_id == draft.release_id,
            )
        )
        is not None
    ):
        raise _conflict("RELEASE_ALREADY_PUBLISHED", "The release is already published.")
    if _head(context, draft.branch_id) != parent:
        raise _conflict("RELEASE_PARENT_CONFLICT", "The active release has changed.")
    if parent is not None:
        prior = read_draft_release(context, parent)
        if draft.coverage_start > prior.coverage_start or draft.as_of < prior.as_of:
            raise _conflict(
                "RELEASE_COVERAGE_REGRESSION", "Publication cannot reduce coverage history."
            )


def _lock_key(context, key_hash: str) -> None:
    context.connection.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
        {
            "scope": f"finsight:publish-key:{context.access.organization_id}:"
            f"{context.access.user_id}:{key_hash}"
        },
    )


def publish_release(
    engine,
    token,
    codec,
    store,
    release_id,
    command,
    key,
    request_id,
    slots,
    *,
    max_rows,
    max_columns,
):
    key_hash = sha256(key.encode("ascii")).hexdigest()
    request_hash = sha256((str(release_id) + "|" + command.model_dump_json()).encode()).hexdigest()
    with release_request(engine, token, codec, request_id) as context:
        _lock_key(context, key_hash)
        replay = _replay(context, release_id, key_hash, request_hash)
        if replay is not None:
            return replay
        inputs, validation = load_publishable_release(context, release_id, request_id)
        _preconditions(context, inputs.draft, command.parent_release_id)
    with dataset_file_slot(slots):
        try:
            scanned = scan_publication_sources(
                store, inputs, max_rows=max_rows, max_columns=max_columns
            )
        except DatasetSourceError:
            with release_request(engine, token, codec, request_id) as context:
                _lock_key(context, key_hash)
                replay = _replay(context, release_id, key_hash, request_hash)
                if replay is not None:
                    return replay
                read_draft_release(context, release_id)
            raise
        with release_request(engine, token, codec, request_id) as context:
            # Auth locks -> per-tenant branch lock. No file I/O while holding locks.
            _lock_key(context, key_hash)
            replay = _replay(context, release_id, key_hash, request_hash)
            if replay is not None:
                return replay
            current, current_validation = load_publishable_release(context, release_id, request_id)
            if (
                current.checksum != inputs.checksum
                or current_validation.validation_id != validation.validation_id
            ):
                raise _conflict("RELEASE_INPUT_MISMATCH", "Release inputs changed.")
            _preconditions(context, current.draft, command.parent_release_id, lock=True)
            confirm_publication_sources(context, current, scanned)
            context.connection.execute(
                insert(ReleasePublication).values(
                    organization_id=context.access.organization_id,
                    release_id=release_id,
                    branch_id=current.draft.branch_id,
                    parent_release_id=command.parent_release_id,
                    published_by=context.access.user_id,
                    manifest_hash=current_validation.input_checksum,
                    idempotency_key_hash=key_hash,
                    request_hash=request_hash,
                )
            )
            if command.parent_release_id is None:
                context.connection.execute(
                    insert(BranchReleaseHead).values(
                        organization_id=context.access.organization_id,
                        branch_id=current.draft.branch_id,
                        release_id=release_id,
                    )
                )
            else:
                switched = context.connection.scalar(
                    update(BranchReleaseHead)
                    .where(
                        BranchReleaseHead.organization_id == context.access.organization_id,
                        BranchReleaseHead.branch_id == current.draft.branch_id,
                        BranchReleaseHead.release_id == command.parent_release_id,
                    )
                    .values(release_id=release_id)
                    .returning(BranchReleaseHead.release_id)
                )
                if switched is None:
                    raise _conflict("RELEASE_PARENT_CONFLICT", "The active release has changed.")
            record_success(
                context.connection,
                AuditEvent(
                    organization_id=context.access.organization_id,
                    branch_id=current.draft.branch_id,
                    actor_kind="user",
                    actor_id=context.access.user_id,
                    action="release.publish",
                    resource_type="data_release",
                    resource_id=release_id,
                    outcome="succeeded",
                    request_id=request_id,
                ),
            )
            return read_publication(context, release_id)
