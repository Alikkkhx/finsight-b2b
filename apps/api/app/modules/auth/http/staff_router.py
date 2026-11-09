"""HTTP adapter for tenant-scoped staff management."""

import time
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request

from app.core.errors import RESPONSE_HEADERS, ErrorResponse
from app.modules.auth.access.service import (
    AccessConflict,
    AccessControlError,
    AccessDenied,
    AccessTargetMissing,
)
from app.modules.auth.http.cookies import access_cookie, cookie_names
from app.modules.auth.http.limiter import RateLimited
from app.modules.auth.http.protocol import CsrfBinding
from app.modules.auth.http.router import MUTATION_HEADERS, SESSION_SECURITY
from app.modules.auth.http.staff_schemas import (
    CreateStaffRequest,
    ReplaceStaffAccessRequest,
    StaffListResponse,
    StaffMemberResponse,
    StaffVersionRequest,
)
from app.modules.auth.sessions.errors import SessionError
from app.modules.auth.sessions.tokens import FAMILY_SECONDS
from app.modules.auth.staff import (
    StaffInputError,
    change_staff_access,
    create_staff,
    deactivate_staff,
    list_staff,
    staff_transaction,
)

MANAGEMENT_ERRORS = {
    code: {"model": ErrorResponse, "headers": RESPONSE_HEADERS}
    for code in (400, 401, 403, 413, 429, 503)
}

router = APIRouter(
    prefix="/api/v1/users",
    tags=["staff"],
    responses=MANAGEMENT_ERRORS,
)

WRITE_SECURITY = SESSION_SECURITY | MUTATION_HEADERS
WRITE_RESPONSES = {409: {"model": ErrorResponse, "headers": RESPONSE_HEADERS}}
ITEM_RESPONSES = WRITE_RESPONSES | {
    404: {
        "model": ErrorResponse,
        "headers": RESPONSE_HEADERS,
        "description": "Staff member was not found in the authenticated organization.",
    }
}


def _check_write_csrf(request, resources, token):
    claims = resources.codec.decode_access(token)
    names = cookie_names(request.app.state.settings)
    resources.csrf.validate(
        request.state.auth_cookies.get(names.csrf, ""),
        request.state.csrf_header,
        binding=CsrfBinding(
            claims.organization_id, claims.session_id, int(time.time()) + FAMILY_SECONDS
        ),
    )


@contextmanager
def staff_request(request: Request, *, write=False, target_user_id=None):
    """Authorize a management operation in the transaction used by its caller."""
    resources = request.app.state.auth_resources
    token = access_cookie(request)
    if write:
        _check_write_csrf(request, resources, token)
    request_id = UUID(request.state.request_id)
    try:
        with staff_transaction(
            resources.engine,
            token,
            resources.codec,
            request_id,
            write=write,
            target_user_id=target_user_id,
        ) as context:
            yield context, request_id
    except AccessTargetMissing:
        raise HTTPException(404) from None
    except AccessConflict:
        raise HTTPException(409) from None
    except AccessDenied:
        raise HTTPException(403) from None
    except StaffInputError:
        raise HTTPException(400) from None
    except AccessControlError:
        raise SessionError() from None


@router.get(
    "",
    response_model=StaffListResponse,
    operation_id="listStaff",
    openapi_extra=SESSION_SECURITY,
)
def read_staff(
    request: Request, limit: Annotated[int, Query(ge=1, le=100)] = 25, after: UUID | None = None
):
    with staff_request(request) as (context, _):
        items, next_cursor = list_staff(context, limit=limit, after=after)
        return StaffListResponse(
            items=[StaffMemberResponse.model_validate(item) for item in items],
            next_cursor=next_cursor,
        )


@router.post(
    "",
    response_model=StaffMemberResponse,
    status_code=201,
    operation_id="createStaff",
    openapi_extra=WRITE_SECURITY,
    responses={201: {"headers": RESPONSE_HEADERS}, **WRITE_RESPONSES},
)
def add_staff(payload: CreateStaffRequest, request: Request):
    with staff_request(request, write=True) as (context, request_id):
        slots = request.app.state.auth_resources.password_slots
        if not slots.acquire(blocking=False):
            raise RateLimited(1)
        try:
            result = create_staff(
                context, payload.email, payload.password, payload.assignment, request_id
            )
        finally:
            slots.release()
        return StaffMemberResponse.model_validate(result)


@router.put(
    "/{user_id}/access",
    response_model=StaffMemberResponse,
    operation_id="replaceStaffAccess",
    openapi_extra=WRITE_SECURITY,
    responses=ITEM_RESPONSES,
)
def replace_staff_access(user_id: UUID, payload: ReplaceStaffAccessRequest, request: Request):
    with staff_request(request, write=True, target_user_id=user_id) as (context, request_id):
        result = change_staff_access(
            context,
            user_id,
            payload.assignment,
            int(payload.expected_authorization_version),
            request_id,
        )
        return StaffMemberResponse.model_validate(result)


@router.post(
    "/{user_id}/deactivate",
    response_model=StaffMemberResponse,
    operation_id="deactivateStaff",
    openapi_extra=WRITE_SECURITY,
    responses=ITEM_RESPONSES,
)
def deactivate_staff_member(user_id: UUID, payload: StaffVersionRequest, request: Request):
    with staff_request(request, write=True, target_user_id=user_id) as (context, request_id):
        result = deactivate_staff(
            context, user_id, int(payload.expected_authorization_version), request_id
        )
        return StaffMemberResponse.model_validate(result)
