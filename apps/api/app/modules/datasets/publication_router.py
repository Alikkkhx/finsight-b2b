"""Authenticated publication, immutable receipt and current branch release."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Request, Response
from pydantic import ValidationError

from app.core.errors import RESPONSE_HEADERS, ErrorResponse, error_response
from app.modules.auth.http.cookies import access_cookie, check_access_csrf
from app.modules.auth.http.router import MUTATION_HEADERS, SESSION_SECURITY
from app.modules.datasets.dataset_source import DatasetSourceError
from app.modules.datasets.publication_schemas import PublicationResponse, PublishReleaseRequest
from app.modules.datasets.publication_service import (
    publish_release,
    read_active_release,
    read_publication,
)
from app.modules.datasets.release_service import release_request
from app.modules.datasets.upload_schemas import IdempotencyKey

router = APIRouter(tags=["data-releases"])
_ERRORS = {
    status: {"model": ErrorResponse, "headers": RESPONSE_HEADERS}
    for status in (400, 401, 403, 404, 409, 413, 422, 429, 503)
}
_ERRORS[429]["headers"] = RESPONSE_HEADERS | {
    "Retry-After": {"description": "Seconds before retry", "schema": {"type": "integer"}}
}


@router.post(
    "/api/v1/data-releases/{release_id}/publish",
    operation_id="publishDataRelease",
    status_code=201,
    response_model=PublicationResponse,
    responses={
        201: {"headers": RESPONSE_HEADERS | {"Location": {"schema": {"type": "string"}}}},
        **_ERRORS,
    },
    openapi_extra=SESSION_SECURITY | MUTATION_HEADERS,
)
def publish(
    request: Request,
    response: Response,
    release_id: UUID,
    command: PublishReleaseRequest,
    idempotency_key: Annotated[IdempotencyKey, Header(alias="Idempotency-Key")],
):
    state = request.app.state
    resources = state.auth_resources
    token = access_cookie(request)
    check_access_csrf(request, token)
    if request.headers.getlist("idempotency-key") != [idempotency_key]:
        return error_response(request.state.request_id, 400, "BAD_REQUEST", "Invalid request.")
    try:
        receipt = publish_release(
            resources.engine,
            token,
            resources.codec,
            state.health_resources.storage,
            release_id,
            command,
            idempotency_key,
            UUID(request.state.request_id),
            state.dataset_file_slots,
            max_rows=state.settings.csv_preview_max_rows,
            max_columns=state.settings.csv_preview_max_columns,
        )
    except (DatasetSourceError, ValidationError) as error:
        return _error(request, error)
    response.headers["Location"] = f"/api/v1/data-releases/{release_id}/publication"
    return receipt


@router.get(
    "/api/v1/data-releases/{release_id}/publication",
    operation_id="readDataReleasePublication",
    response_model=PublicationResponse,
    responses=_ERRORS,
    openapi_extra=SESSION_SECURITY,
)
def publication(request: Request, release_id: UUID):
    return _read(request, read_publication, release_id)


@router.get(
    "/api/v1/branches/{branch_id}/data-release",
    operation_id="readActiveBranchDataRelease",
    response_model=PublicationResponse,
    responses=_ERRORS,
    openapi_extra=SESSION_SECURITY,
)
def active_release(request: Request, branch_id: UUID):
    return _read(request, read_active_release, branch_id)


def _read(request, reader, resource_id):
    resources = request.app.state.auth_resources
    try:
        with release_request(
            resources.engine,
            access_cookie(request),
            resources.codec,
            UUID(request.state.request_id),
        ) as context:
            return reader(context, resource_id)
    except (DatasetSourceError, ValidationError) as error:
        return _error(request, error)


def _error(request, error):
    if isinstance(error, DatasetSourceError):
        response = error_response(request.state.request_id, error.status, error.code, str(error))
        if error.status == 429:
            response.headers["Retry-After"] = "1"
        return response
    return error_response(
        request.state.request_id, 503, "RELEASE_UNAVAILABLE", "Publication is unavailable."
    )
