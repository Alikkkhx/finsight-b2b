"""Bounded API for relationship checks over selected dataset versions."""

from uuid import UUID

from fastapi import APIRouter, Request
from starlette.responses import JSONResponse

from app.core.errors import RESPONSE_HEADERS, ErrorResponse, error_response
from app.modules.auth.http.cookies import access_cookie, check_access_csrf
from app.modules.auth.http.router import MUTATION_HEADERS, SESSION_SECURITY
from app.modules.datasets.dataset_source import DatasetSourceError, DatasetSourceRef
from app.modules.datasets.reconciliation_schemas import ReconcileRequest, ReconcileResponse
from app.modules.datasets.reconciliation_service import ReferenceError, reconcile_disbursements

router = APIRouter(prefix="/api/v1/datasets", tags=["datasets"])
_ERRORS = {
    status: {"model": ErrorResponse, "headers": RESPONSE_HEADERS}
    for status in (400, 401, 403, 404, 409, 413, 422, 429, 503)
}


@router.post(
    "/{dataset_id}/reconcile",
    operation_id="reconcileDatasetDisbursements",
    response_model=ReconcileResponse,
    responses=_ERRORS,
    openapi_extra=SESSION_SECURITY | MUTATION_HEADERS,
)
def reconcile(
    request: Request, dataset_id: UUID, command: ReconcileRequest
) -> ReconcileResponse | JSONResponse:
    state = request.app.state
    resources = state.auth_resources
    token = access_cookie(request)
    check_access_csrf(request, token)
    ref = DatasetSourceRef(dataset_id, command.dataset_version_id, UUID(request.state.request_id))
    try:
        return reconcile_disbursements(
            resources.engine,
            token,
            resources.codec,
            state.health_resources.storage,
            ref,
            command,
            state.dataset_file_slots,
            max_rows=state.settings.csv_preview_max_rows,
            max_columns=state.settings.csv_preview_max_columns,
        )
    except DatasetSourceError as error:
        details = [f"source:{error.kind}"] if isinstance(error, ReferenceError) else []
        if error.row is not None:
            details.append(f"row:{error.row}")
        return error_response(
            request.state.request_id,
            error.status,
            error.code,
            str(error),
            details=details,
            headers={"Retry-After": "1"} if error.status == 429 else None,
        )
