"""Start bounded validation and read its persisted, scoped diagnostics."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request
from starlette.responses import JSONResponse

from app.core.errors import RESPONSE_HEADERS, ErrorResponse, error_response
from app.modules.auth.http.cookies import access_cookie, check_access_csrf
from app.modules.auth.http.router import MUTATION_HEADERS, SESSION_SECURITY
from app.modules.datasets.dataset_source import DatasetSourceError, DatasetSourceRef
from app.modules.datasets.quality_schemas import QualityReportResponse, QualityRequest
from app.modules.datasets.quality_service import get_quality_report, validate_quality

router = APIRouter(prefix="/api/v1/datasets", tags=["datasets"])
_ERRORS = {
    status: {"model": ErrorResponse, "headers": RESPONSE_HEADERS}
    for status in (400, 401, 403, 404, 409, 413, 422, 429, 503)
}


def _error(request: Request, error: DatasetSourceError) -> JSONResponse:
    return error_response(
        request.state.request_id,
        error.status,
        error.code,
        str(error),
        details=[f"row:{error.row}"] if error.row is not None else None,
        headers={"Retry-After": "1"} if error.status == 429 else None,
    )


@router.post(
    "/{dataset_id}/validate",
    operation_id="validateDatasetQuality",
    response_model=QualityReportResponse,
    responses=_ERRORS,
    openapi_extra=SESSION_SECURITY | MUTATION_HEADERS,
)
def validate(
    request: Request, dataset_id: UUID, command: QualityRequest
) -> QualityReportResponse | JSONResponse:
    state = request.app.state
    resources = state.auth_resources
    token = access_cookie(request)
    check_access_csrf(request, token)
    ref = DatasetSourceRef(dataset_id, command.dataset_version_id, UUID(request.state.request_id))
    try:
        return validate_quality(
            resources.engine,
            token,
            resources.codec,
            state.health_resources.storage,
            ref,
            command.mapping_version,
            state.dataset_file_slots,
            max_rows=state.settings.csv_preview_max_rows,
            max_columns=state.settings.csv_preview_max_columns,
        )
    except DatasetSourceError as error:
        return _error(request, error)


@router.get(
    "/{dataset_id}/quality",
    operation_id="getDatasetQuality",
    response_model=QualityReportResponse,
    responses=_ERRORS,
    openapi_extra=SESSION_SECURITY,
)
def read(
    request: Request,
    dataset_id: UUID,
    dataset_version_id: Annotated[UUID, Query(description="Exact dataset version.")],
    mapping_version: Annotated[int, Query(ge=1, le=2147483647)],
) -> QualityReportResponse | JSONResponse:
    resources = request.app.state.auth_resources
    ref = DatasetSourceRef(dataset_id, dataset_version_id, UUID(request.state.request_id))
    try:
        return get_quality_report(
            resources.engine, access_cookie(request), resources.codec, ref, mapping_version
        )
    except DatasetSourceError as error:
        return _error(request, error)
