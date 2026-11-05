"""Private HTTP endpoints; all bearer credentials travel only in HttpOnly cookies."""

import time
from uuid import UUID

from fastapi import APIRouter, Request
from starlette.responses import JSONResponse

from app.core.errors import RESPONSE_HEADERS, ErrorResponse, error_response
from app.modules.auth.http.cookies import clear_cookies, cookie_names, set_cookie
from app.modules.auth.http.protocol import AuthProtocolError, CsrfBinding, protected_cookie
from app.modules.auth.http.schemas import AuthResponse, CsrfResponse, IdentityResponse, LoginRequest
from app.modules.auth.http.service import login
from app.modules.auth.sessions.errors import SessionDenied
from app.modules.auth.sessions.service import (
    authenticated_transaction,
    refresh_session_binding,
    revoke_session,
    rotate_session,
)
from app.modules.auth.sessions.tokens import parse_refresh

router = APIRouter(
    prefix="/api/v1/auth",
    tags=["authentication"],
    responses={
        code: {"model": ErrorResponse, "headers": RESPONSE_HEADERS}
        for code in (400, 401, 403, 413, 429, 503)
    },
)

POST_GUARD = {
    "parameters": [
        {
            "name": "X-CSRF-Token",
            "in": "header",
            "required": True,
            "schema": {"type": "string", "maxLength": 256},
            "description": "Signed token returned by getAuthCsrf; must match the CSRF cookie.",
        },
        {
            "name": "Origin",
            "in": "header",
            "required": True,
            "schema": {"type": "string"},
            "description": "Exact configured origin; the browser supplies this header.",
        },
    ]
}


def _settings(request):
    return request.app.state.settings


def _resources(request):
    return request.app.state.auth_resources


def _refresh(request):
    return protected_cookie(
        request.state.auth_cookies.get(cookie_names(_settings(request)).refresh)
    )


def _binding(request):
    route = parse_refresh(_refresh(request))
    return CsrfBinding(route.organization_id, route.session_id, int(time.time()) + 7 * 86400)


def _check_csrf(request, *, login_request=False):
    settings, resources = _settings(request), _resources(request)
    value = request.state.auth_cookies.get(cookie_names(settings).csrf, "")
    header = request.state.csrf_header
    if login_request:
        try:
            return resources.csrf.validate(value, header)
        except AuthProtocolError:
            pass
    return resources.csrf.validate(value, header, binding=_binding(request))


def _attach_pair(request, response, pair):
    resources, settings = _resources(request), _settings(request)
    names = cookie_names(settings)
    claims = resources.codec.decode_access(pair.access_token)
    deadline = int(pair.expires_at.timestamp())
    csrf = resources.csrf.issue(CsrfBinding(pair.organization_id, pair.session_id, deadline))
    set_cookie(
        response,
        settings,
        names.access,
        pair.access_token.get_secret_value(),
        claims.expires_at,
        http_only=True,
    )
    set_cookie(
        response,
        settings,
        names.refresh,
        pair.refresh_token.get_secret_value(),
        deadline,
        http_only=True,
    )
    set_cookie(response, settings, names.csrf, csrf, deadline, http_only=False)


@router.get("/csrf", response_model=CsrfResponse, operation_id="getAuthCsrf")
def csrf(request: Request):
    resources, settings = _resources(request), _settings(request)
    binding = None
    invalid = False
    if request.state.auth_cookies.get(cookie_names(settings).refresh):
        try:
            proof = refresh_session_binding(resources.engine, _refresh(request))
            binding = CsrfBinding(
                proof.organization_id, proof.session_id, int(proof.expires_at.timestamp())
            )
        except SessionDenied:
            invalid = True
    elif request.state.auth_cookies.get(cookie_names(settings).access):
        invalid = True
    existing = request.state.auth_cookies.get(cookie_names(settings).csrf, "")
    try:
        token = resources.csrf.validate(existing, existing, binding=binding)
    except AuthProtocolError:
        token = resources.csrf.issue(binding)
    response = JSONResponse(CsrfResponse(csrf_token=token).model_dump())
    if invalid:
        clear_cookies(response, settings)
    set_cookie(
        response,
        settings,
        cookie_names(settings).csrf,
        token,
        int(token.split(".")[-2]),
        http_only=False,
    )
    return response


@router.post(
    "/login",
    response_model=AuthResponse,
    operation_id="loginWithPassword",
    openapi_extra=POST_GUARD,
)
def password_login(payload: LoginRequest, request: Request):
    _check_csrf(request, login_request=True)
    pair = login(_resources(request), payload, UUID(request.state.request_id))
    response = JSONResponse({"status": "authenticated"})
    _attach_pair(request, response, pair)
    return response


@router.post(
    "/refresh",
    response_model=AuthResponse,
    operation_id="refreshAuthSession",
    openapi_extra=POST_GUARD,
)
def refresh(request: Request):
    _check_csrf(request)
    pair = rotate_session(_resources(request).engine, _refresh(request), _resources(request).codec)
    response = JSONResponse({"status": "authenticated"})
    _attach_pair(request, response, pair)
    return response


@router.post(
    "/logout",
    response_model=AuthResponse,
    operation_id="logoutAuthSession",
    openapi_extra=POST_GUARD,
)
def logout(request: Request):
    names = cookie_names(_settings(request))
    if not request.state.auth_cookies.get(names.refresh) and not request.state.auth_cookies.get(
        names.access
    ):
        _check_csrf(request, login_request=True)
    else:
        _check_csrf(request)
        revoke_session(_resources(request).engine, _refresh(request))
    response = JSONResponse({"status": "logged_out"})
    clear_cookies(response, _settings(request))
    return response


@router.get(
    "/me",
    response_model=IdentityResponse,
    operation_id="getAuthenticatedIdentity",
    openapi_extra={"security": [{"SessionCookie": []}]},
)
def me(request: Request):
    resources = _resources(request)
    value = request.state.auth_cookies.get(cookie_names(_settings(request)).access)
    if value is None:
        raise SessionDenied()
    token = protected_cookie(value)
    with authenticated_transaction(resources.engine, token, resources.codec) as context:
        access = context.access
        return IdentityResponse(
            organization_id=access.organization_id,
            user_id=access.user_id,
            roles=sorted(access.roles),
            branch_ids=sorted(access.branch_ids),
            permissions=sorted(access.permissions),
            authorization_version=access.authorization_version,
        )


async def auth_denied(request, error):
    response = error_response(
        request.state.request_id, 401, "UNAUTHENTICATED", "Authentication required."
    )
    if request.url.path in ("/api/v1/auth/refresh", "/api/v1/auth/logout", "/api/v1/auth/me"):
        clear_cookies(response, _settings(request), access_only=request.url.path.endswith("/me"))
    return response


async def auth_forbidden(request, error):
    return error_response(request.state.request_id, 403, "FORBIDDEN", "Access denied.")


async def auth_unavailable(request, error):
    return error_response(
        request.state.request_id, 503, "AUTH_UNAVAILABLE", "Authentication service unavailable."
    )


async def auth_limited(request, error):
    return error_response(
        request.state.request_id,
        429,
        "RATE_LIMITED",
        "Too many requests.",
        headers={"Retry-After": str(error.retry_after)},
    )
