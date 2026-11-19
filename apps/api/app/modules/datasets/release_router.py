"""Create and retrieve branch release drafts through the same-origin API."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Request, Response
from starlette.responses import JSONResponse

from app.core.errors import RESPONSE_HEADERS, ErrorResponse, error_response
from app.modules.auth.http.cookies import access_cookie, check_access_csrf
from app.modules.auth.http.router import MUTATION_HEADERS, SESSION_SECURITY
from app.modules.datasets.dataset_source import DatasetSourceError
from app.modules.datasets.release_schemas import (
    DataReleaseResponse,
    DraftReleaseRequest,
    DraftReleaseResponse,
)
from app.modules.datasets.release_service import (
    create_draft_release,
    read_release_status,
    release_request,
)
from app.modules.datasets.upload_schemas import IdempotencyKey

router = APIRouter(prefix="/api/v1/data-releases", tags=["data-releases"])
_ERRORS = {
    status: {"model": ErrorResponse, "headers": RESPONSE_HEADERS}
    for status in (400, 401, 403, 404, 409, 413, 422, 429, 503)
}
_LOCATION = {"description": "URL of the stored draft", "schema": {"type": "string"}}


@router.post(
    "",
    operation_id="createDraftDataRelease",
    status_code=201,
    response_model=DraftReleaseResponse,
    responses={201: {"headers": RESPONSE_HEADERS | {"Location": _LOCATION}}, **_ERRORS},
    openapi_extra=SESSION_SECURITY | MUTATION_HEADERS,
)
def create_release(
    request: Request,
    response: Response,
    command: DraftReleaseRequest,
    idempotency_key: Annotated[IdempotencyKey, Header(alias="Idempotency-Key")],
) -> DraftReleaseResponse | JSONResponse:
    resources = request.app.state.auth_resources
    token = access_cookie(request)
    check_access_csrf(request, token)
    request_id = UUID(request.state.request_id)
    if request.headers.getlist("idempotency-key") != [idempotency_key]:
        return error_response(request.state.request_id, 400, "BAD_REQUEST", "Invalid request.")
    try:
        with release_request(resources.engine, token, resources.codec, request_id) as context:
            draft = create_draft_release(context, command, idempotency_key, request_id)
    except DatasetSourceError as error:
        return error_response(request.state.request_id, error.status, error.code, str(error))
    response.headers["Location"] = f"/api/v1/data-releases/{draft.release_id}"
    return draft


@router.get(
    "/{release_id}",
    operation_id="readDraftDataRelease",
    response_model=DataReleaseResponse,
    responses={status: _ERRORS[status] for status in (400, 401, 403, 404, 422, 429, 503)},
    openapi_extra=SESSION_SECURITY,
)
def read_release(request: Request, release_id: UUID) -> DataReleaseResponse | JSONResponse:
    resources = request.app.state.auth_resources
    token = access_cookie(request)
    request_id = UUID(request.state.request_id)
    try:
        with release_request(resources.engine, token, resources.codec, request_id) as context:
            return read_release_status(context, release_id)
    except DatasetSourceError as error:
        return error_response(request.state.request_id, error.status, error.code, str(error))
