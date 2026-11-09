"""Persist a trusted parse request and its outbox event in the caller's transaction."""

from uuid import UUID

from sqlalchemy import and_, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.modules.audit.schemas import AuditEvent
from app.modules.audit.service import record_success
from app.modules.auth.sessions.schemas import AuthenticatedContext
from app.modules.branches.models import Branch
from app.modules.datasets.models import DatasetVersion
from app.modules.jobs.models import Job, OutboxEvent
from app.modules.jobs.schemas import ParseJobRequest


class JobQueueError(RuntimeError):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code


def enqueue_parse_job(context: AuthenticatedContext, command: ParseJobRequest) -> UUID:
    """Use a fresh authenticated context and a stable server-generated job ID."""
    if (
        not isinstance(context, AuthenticatedContext)
        or not context.connection.in_transaction()
        or context.connection.connection.driver_connection.autocommit
    ):
        raise TypeError("Enqueue requires an authenticated tenant transaction")
    if not isinstance(command, ParseJobRequest):
        raise TypeError("Enqueue requires a typed parse request")
    request = ParseJobRequest.model_validate(command)
    connection, access = context.connection, context.access
    org = access.organization_id
    if "data:import" not in access.permissions:
        raise JobQueueError(403, "FORBIDDEN", "Access denied.")
    source = connection.execute(
        select(DatasetVersion.branch_id, Branch.status)
        .join(
            Branch,
            and_(
                Branch.organization_id == DatasetVersion.organization_id,
                Branch.id == DatasetVersion.branch_id,
            ),
        )
        .where(
            DatasetVersion.organization_id == org, DatasetVersion.id == request.dataset_version_id
        )
    ).one_or_none()
    if source is None or not access.allows("data:import", (source.branch_id,)):
        raise JobQueueError(404, "NOT_FOUND", "Resource not found.")
    if source.status != "active":
        raise JobQueueError(409, "JOB_SOURCE_INACTIVE", "This branch cannot accept a new job.")

    # The statement writes both records or neither, even if a caller handles a failure.
    inserted = (
        pg_insert(Job.__table__)
        .values(
            id=request.job_id,
            organization_id=org,
            branch_id=source.branch_id,
            requested_by=access.user_id,
            dataset_version_id=request.dataset_version_id,
            delimiter=request.delimiter,
        )
        .on_conflict_do_nothing(index_elements=[Job.id])
        .returning(Job.organization_id, Job.branch_id, Job.id)
        .cte("inserted_job")
    )
    queued = connection.scalar(
        insert(OutboxEvent.__table__)
        .from_select(
            ["organization_id", "branch_id", "job_id"],
            select(inserted.c.organization_id, inserted.c.branch_id, inserted.c.id),
            include_defaults=False,
        )
        .returning(OutboxEvent.job_id)
    )
    if queued is not None:
        record_success(
            connection,
            AuditEvent(
                organization_id=org,
                actor_kind="user",
                actor_id=access.user_id,
                branch_id=source.branch_id,
                action="job.queue",
                resource_type="job",
                resource_id=queued,
                outcome="succeeded",
                request_id=request.request_id,
            ),
        )
        return queued

    existing = connection.scalar(
        select(Job.id)
        .join(
            OutboxEvent,
            and_(
                OutboxEvent.organization_id == Job.organization_id,
                OutboxEvent.branch_id == Job.branch_id,
                OutboxEvent.job_id == Job.id,
            ),
        )
        .where(
            Job.organization_id == org,
            Job.branch_id == source.branch_id,
            Job.id == request.job_id,
            Job.requested_by == access.user_id,
            Job.dataset_version_id == request.dataset_version_id,
            Job.kind == "parse_file",
            Job.delimiter == request.delimiter,
        )
    )
    if existing is None:
        raise JobQueueError(
            409, "JOB_REQUEST_CONFLICT", "The job ID already has a different request."
        )
    return existing
