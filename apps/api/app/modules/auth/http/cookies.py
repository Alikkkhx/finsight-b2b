"""One host-only cookie policy; never expose bearer credentials in JSON."""

import time
from dataclasses import dataclass


@dataclass(frozen=True)
class CookieNames:
    access: str
    refresh: str
    csrf: str


def cookie_names(settings) -> CookieNames:
    prefix = "finsight_" if settings.auth_insecure_local else "__Host-finsight-"
    return CookieNames(prefix + "access", prefix + "refresh", prefix + "csrf")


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
