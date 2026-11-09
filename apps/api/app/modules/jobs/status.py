"""Read a job and its attempts in one authorized database snapshot."""

from uuid import UUID

from pydantic import SecretStr, ValidationError
from sqlalchemy import Engine, and_, select
from sqlalchemy.exc import SQLAlchemyError

from app.modules.audit.schemas import AuditEvent, AuditMetadata
from app.modules.audit.service import AuditWriteError, record_denial
from app.modules.auth.sessions.schemas import AuthenticatedContext
from app.modules.auth.sessions.service import authenticated_transaction
from app.modules.auth.sessions.tokens import TokenCodec
from app.modules.jobs.models import Job, JobAttempt
from app.modules.jobs.schemas import JobAttemptStatus, JobStatus


class JobStatusError(RuntimeError):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code


def _unavailable() -> JobStatusError:
    return JobStatusError(503, "JOB_STATUS_UNAVAILABLE", "Job status is temporarily unavailable.")


def _status_for(context: AuthenticatedContext, job_id: UUID) -> JobStatus:
    access = context.access
    if "data:import" not in access.permissions:
        raise JobStatusError(403, "FORBIDDEN", "Access denied.")

    query = (
        select(
            Job.state,
            Job.dataset_version_id,
            Job.created_at,
            Job.started_at,
            Job.finished_at,
            Job.error_code,
            JobAttempt.ordinal.label("attempt_ordinal"),
            JobAttempt.state.label("attempt_state"),
            JobAttempt.started_at.label("attempt_started_at"),
            JobAttempt.finished_at.label("attempt_finished_at"),
            JobAttempt.error_code.label("attempt_error_code"),
        )
        .select_from(Job)
        .outerjoin(
            JobAttempt,
            and_(
                JobAttempt.organization_id == Job.organization_id,
                JobAttempt.branch_id == Job.branch_id,
                JobAttempt.job_id == Job.id,
            ),
        )
        .where(
            Job.organization_id == access.organization_id,
            Job.branch_id.in_(access.branch_ids),
            Job.id == job_id,
            Job.kind == "parse_file",
        )
        .order_by(JobAttempt.ordinal)
    )
    if "organization_admin" not in access.roles:
        query = query.where(Job.requested_by == access.user_id)
    rows = context.connection.execute(query).all()
    if not rows:
        raise JobStatusError(404, "NOT_FOUND", "Resource not found.")

    job = rows[0]
    return JobStatus(
        job_id=job_id,
        kind="parse_file",
        state=job.state,
        dataset_version_id=job.dataset_version_id,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
        error_code=job.error_code,
        attempts=[
            JobAttemptStatus(
                ordinal=row.attempt_ordinal,
                state=row.attempt_state,
                started_at=row.attempt_started_at,
                finished_at=row.attempt_finished_at,
                error_code=row.attempt_error_code,
            )
            for row in rows
            if row.attempt_ordinal is not None
        ],
    )


def get_job_status(
    engine: Engine, token: SecretStr, codec: TokenCodec, job_id: UUID, request_id: UUID
) -> JobStatus:
    access = None
    try:
        with authenticated_transaction(engine, token, codec) as context:
            access = context.access
            return _status_for(context, job_id)
    except JobStatusError:
        if access is not None:
            # Record the denial after rollback with a resource the caller can reference.
            try:
                record_denial(
                    engine,
                    AuditEvent(
                        organization_id=access.organization_id,
                        actor_kind="user",
                        actor_id=access.user_id,
                        action="access.check",
                        resource_type="organization",
                        resource_id=access.organization_id,
                        outcome="denied",
                        request_id=request_id,
                        metadata=AuditMetadata(reason_code="NOT_AUTHORIZED"),
                    ),
                )
            except AuditWriteError:
                raise _unavailable() from None
        raise
    except SQLAlchemyError, ValidationError:
        raise _unavailable() from None
