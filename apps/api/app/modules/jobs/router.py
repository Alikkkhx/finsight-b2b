"""Cookie-authenticated read-only endpoint for parse-job status."""

from uuid import UUID

from fastapi import APIRouter, Request
from starlette.responses import JSONResponse

from app.core.errors import RESPONSE_HEADERS, ErrorResponse, error_response
from app.modules.auth.http.cookies import access_cookie
from app.modules.auth.http.router import SESSION_SECURITY
from app.modules.jobs.schemas import JobStatus
from app.modules.jobs.status import JobStatusError, get_job_status

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])
_ERRORS = {
    status: {"model": ErrorResponse, "headers": RESPONSE_HEADERS}
    for status in (400, 401, 403, 404, 422, 429, 503)
}


@router.get(
    "/{job_id}",
    operation_id="getJobStatus",
    response_model=JobStatus,
    responses=_ERRORS,
    openapi_extra=SESSION_SECURITY,
)
def read_job(request: Request, job_id: UUID) -> JobStatus | JSONResponse:
    resources = request.app.state.auth_resources
    request_id = request.state.request_id
    try:
        return get_job_status(
            resources.engine,
            access_cookie(request),
            resources.codec,
            job_id,
            UUID(request_id),
        )
    except JobStatusError as error:
        return error_response(request_id, error.status, error.code, str(error))
