"""One host-only cookie policy; never expose bearer credentials in JSON."""

import time
from dataclasses import dataclass

from pydantic import SecretStr
from starlette.requests import Request

from app.modules.auth.http.protocol import CsrfBinding, protected_cookie
from app.modules.auth.sessions.errors import SessionDenied
from app.modules.auth.sessions.tokens import FAMILY_SECONDS


@dataclass(frozen=True)
class CookieNames:
    access: str
    refresh: str
    csrf: str


def cookie_names(settings) -> CookieNames:
    prefix = "finsight_" if settings.auth_insecure_local else "__Host-finsight-"
    return CookieNames(prefix + "access", prefix + "refresh", prefix + "csrf")


def access_cookie(request: Request) -> SecretStr:
    names = cookie_names(request.app.state.settings)
    value = request.state.auth_cookies.get(names.access)
    if value is None:
        raise SessionDenied()
    return protected_cookie(value)


def check_access_csrf(request: Request, token: SecretStr) -> None:
    resources = request.app.state.auth_resources
    claims = resources.codec.decode_access(token)
    names = cookie_names(request.app.state.settings)
    resources.csrf.validate(
        request.state.auth_cookies.get(names.csrf, ""),
        request.state.csrf_header,
        binding=CsrfBinding(
            claims.organization_id, claims.session_id, int(time.time()) + FAMILY_SECONDS
        ),
    )


def set_cookie(response, settings, name, value, deadline, *, http_only):
    response.set_cookie(
        name,
        value,
        max_age=max(0, int(deadline) - int(time.time())),
        path="/",
        secure=not settings.auth_insecure_local,
        httponly=http_only,
        samesite="lax",
    )


def clear_cookies(response, settings, *, access_only=False):
    names = cookie_names(settings)
    for name in (names.access,) if access_only else (names.access, names.refresh, names.csrf):
        response.delete_cookie(
            name,
            path="/",
            secure=not settings.auth_insecure_local,
            httponly=name != names.csrf,
            samesite="lax",
        )
