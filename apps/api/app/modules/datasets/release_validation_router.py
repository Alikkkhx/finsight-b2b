"""Safe release validation endpoints with fresh authorization and bounded input."""

from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import ValidationError
from starlette.responses import JSONResponse

from app.core.errors import RESPONSE_HEADERS, ErrorResponse, error_response
from app.modules.auth.http.cookies import access_cookie, check_access_csrf
from app.modules.auth.http.router import MUTATION_HEADERS, SESSION_SECURITY
from app.modules.datasets.dataset_source import DatasetSourceError
from app.modules.datasets.release_validation_schemas import (
    ReleaseValidationRequest,
    ReleaseValidationResponse,
)
from app.modules.datasets.release_validation_service import (
    read_release_validation,
    validate_release,
)

router = APIRouter(prefix="/api/v1/data-releases", tags=["data-releases"])
_ERRORS = {
    status: {"model": ErrorResponse, "headers": RESPONSE_HEADERS}
    for status in (400, 401, 403, 404, 409, 413, 422, 429, 503)
}


@router.post(
    "/{release_id}/validate",
    operation_id="validateDataRelease",
    response_model=ReleaseValidationResponse,
    responses=_ERRORS,
    openapi_extra=SESSION_SECURITY | MUTATION_HEADERS,
)
def validate(request: Request, release_id: UUID, command: ReleaseValidationRequest):
    state = request.app.state
    resources = state.auth_resources
    token = access_cookie(request)
    check_access_csrf(request, token)
    try:
        return validate_release(
            resources.engine,
            token,
            resources.codec,
            state.health_resources.storage,
            release_id,
            command.control_id,
            UUID(request.state.request_id),
            state.dataset_file_slots,
            max_rows=state.settings.csv_preview_max_rows,
            max_columns=state.settings.csv_preview_max_columns,
        )
    except DatasetSourceError as error:
        return _error(request, error)
    except ValidationError:
        return error_response(
            request.state.request_id,
            503,
            "RELEASE_UNAVAILABLE",
            "Release validation is unavailable.",
        )


@router.get(
    "/{release_id}/validation",
    operation_id="readDataReleaseValidation",
    response_model=ReleaseValidationResponse,
    responses=_ERRORS,
    openapi_extra=SESSION_SECURITY,
)
def read_validation(request: Request, release_id: UUID):
    resources = request.app.state.auth_resources
    try:
        return read_release_validation(
            resources.engine,
            access_cookie(request),
            resources.codec,
            release_id,
            UUID(request.state.request_id),
        )
    except DatasetSourceError as error:
        return _error(request, error)
    except ValidationError:
        return error_response(
            request.state.request_id,
            503,
            "RELEASE_UNAVAILABLE",
            "Release validation is unavailable.",
        )


def _error(request, error) -> JSONResponse:
    return error_response(
        request.state.request_id,
        error.status,
        error.code,
        str(error),
        headers={"Retry-After": "1"} if error.status == 429 else None,
    )
