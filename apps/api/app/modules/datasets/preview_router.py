"""HTTP adapter for authorized CSV previews of explicit dataset versions."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request
from starlette.responses import JSONResponse

from app.core.errors import RESPONSE_HEADERS, ErrorResponse, error_response
from app.modules.auth.http.cookies import access_cookie
from app.modules.auth.http.router import SESSION_SECURITY
from app.modules.datasets.csv_preview import CsvDelimiter
from app.modules.datasets.dataset_source import DatasetSourceError, DatasetSourceRef
from app.modules.datasets.preview_service import PreviewResponse, preview_dataset

router = APIRouter(prefix="/api/v1/datasets", tags=["datasets"])
_ERRORS = {
    status: {"model": ErrorResponse, "headers": RESPONSE_HEADERS}
    for status in (400, 401, 403, 404, 409, 422, 429, 503)
}
_ERRORS[429] = {
    "model": ErrorResponse,
    "headers": {
        **RESPONSE_HEADERS,
        "Retry-After": {
            "description": "Seconds before retrying.",
            "schema": {"type": "integer", "minimum": 1},
        },
    },
}


@router.get(
    "/{dataset_id}/preview",
    response_model=PreviewResponse,
    operation_id="previewDatasetCsv",
    responses=_ERRORS,
    openapi_extra=SESSION_SECURITY,
)
def preview(
    request: Request,
    dataset_id: UUID,
    dataset_version_id: Annotated[UUID, Query(description="Exact dataset version to read.")],
    delimiter: Annotated[CsvDelimiter, Query(description="Explicit CSV delimiter.")],
) -> PreviewResponse | JSONResponse:
    state = request.app.state
    resources = state.auth_resources
    request_id = request.state.request_id
    try:
        return preview_dataset(
            resources.engine,
            access_cookie(request),
            resources.codec,
            state.health_resources.storage,
            DatasetSourceRef(dataset_id, dataset_version_id, UUID(request_id)),
            delimiter,
            state.dataset_file_slots,
            max_rows=state.settings.csv_preview_max_rows,
            max_columns=state.settings.csv_preview_max_columns,
        )
    except DatasetSourceError as error:
        return error_response(
            request_id,
            error.status,
            error.code,
            str(error),
            details=[f"row:{error.row}"] if error.row is not None else None,
            headers={"Retry-After": "1"} if error.status == 429 else None,
        )
