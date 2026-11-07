"""Bounded auth transport before JSON parsing; no client-controlled proxy identity."""

import asyncio
import re
import socket
from time import monotonic

from starlette.concurrency import run_in_threadpool

from app.core.errors import error_response
from app.core.logging import event
from app.modules.auth.http.cookies import cookie_names
from app.modules.auth.http.limiter import RateLimited
from app.modules.auth.http.protocol import AuthProtocolError, client_address
from app.modules.auth.sessions.errors import SessionError

PATHS = {
    f"/api/v1/auth/{name}": ("GET" if name in ("csrf", "me") else "POST")
    for name in ("csrf", "login", "refresh", "logout", "me")
}


async def admission_address(scope, values, settings):
    peer = (scope.get("client") or (None, 0))[0]
    claimed = values.get(b"x-finsight-client-ip", [])
    if not claimed:
        return client_address(peer)
    if len(claimed) != 1 or settings.auth_edge_peer is None:
        raise AuthProtocolError()
    address = client_address(claimed[0])
    try:
        endpoints = await asyncio.wait_for(
            asyncio.get_running_loop().getaddrinfo(
                settings.auth_edge_peer, None, family=socket.AF_INET, type=socket.SOCK_STREAM
            ),
            timeout=1,
        )
    except OSError, TimeoutError:
        raise SessionError() from None
    # This is the exact IPv4 TCP peer on the owned Docker backend network.
    if {endpoint[4][0] for endpoint in endpoints} != {peer}:
        raise AuthProtocolError()
    return address


class AuthTransportMiddleware:
    def __init__(self, app, settings):
        self.app, self.settings = app, settings

    async def __call__(self, scope, receive, send):
        path = scope.get("path")
        if scope["type"] != "http" or path not in PATHS or scope["method"] != PATHS[path]:
            await self.app(scope, receive, send)
            return

        async def respond(status, code, message, *, headers=None):
            response = error_response(
                scope["state"]["request_id"], status, code, message, headers=headers
            )
            await response(scope, receive, guarded_send)

        async def guarded_send(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers += [
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"),
                    (b"vary", b"Cookie, Origin"),
                ]
                message = {**message, "headers": headers}
            await send(message)

        values = {}
        for key, value in scope.get("headers", []):
            values.setdefault(key.lower(), []).append(value.decode("latin1"))
        try:
            if scope.get("query_string") or b"authorization" in values:
                raise AuthProtocolError()
            if not self.settings.auth_insecure_local and scope.get("scheme") != "https":
                await respond(403, "FORBIDDEN", "Access denied.")
                return
            origins = values.get(b"origin", [])
            if (
                len(origins) > 1
                or origins
                and origins[0] != self.settings.auth_public_origin
                or scope["method"] == "POST"
                and not origins
                or values.get(b"sec-fetch-site") == ["cross-site"]
            ):
                await respond(403, "FORBIDDEN", "Access denied.")
                return
            names = cookie_names(self.settings)
            wanted = {names.access, names.refresh, names.csrf}
            cookies = {}
            for raw in values.get(b"cookie", []):
                if len(raw) > 16384:
                    raise AuthProtocolError()
                for item in raw.split(";"):
                    name, separator, value = item.strip().partition("=")
                    if name not in wanted:
                        continue
                    if (
                        not separator
                        or name in cookies
                        or len(value) > 4096
                        or re.fullmatch(r"[A-Za-z0-9._-]+", value) is None
                    ):
                        raise AuthProtocolError()
                    cookies[name] = value
            scope["state"]["auth_cookies"] = cookies
            csrf_headers = values.get(b"x-csrf-token", [])
            if len(csrf_headers) > 1 or csrf_headers and len(csrf_headers[0]) > 256:
                raise AuthProtocolError()
            scope["state"]["csrf_header"] = csrf_headers[0] if csrf_headers else ""
            peer = await admission_address(scope, values, self.settings)
            kind = path.rsplit("/", 1)[-1] + "_ip"
            resources = scope["app"].state.auth_resources
            await run_in_threadpool(resources.limiter.consume, kind, peer)
            lengths = values.get(b"content-length", [])
            if (
                len(values.get(b"content-type", [])) > 1
                or lengths
                and b"transfer-encoding" in values
            ):
                raise AuthProtocolError()
            if (
                len(lengths) > 1
                or lengths
                and (not lengths[0].isascii() or not lengths[0].isdigit())
            ):
                raise AuthProtocolError()
            declared = int(lengths[0]) if lengths else None
            maximum = 8192 if path.endswith("/login") else 0
            if declared is not None and declared > maximum:
                await respond(
                    413,
                    "REQUEST_TOO_LARGE",
                    "Request body is too large.",
                    headers={"Connection": "close"},
                )
                return
            if (
                path.endswith("/login")
                and values.get(b"content-type", [""])[0].split(";")[0].strip().lower()
                != "application/json"
            ):
                raise AuthProtocolError()
            body, deadline = bytearray(), monotonic() + 5
            while True:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise AuthProtocolError()
                message = await asyncio.wait_for(receive(), remaining)
                if message["type"] != "http.request":
                    raise AuthProtocolError()
                chunk = message.get("body", b"")
                if len(body) + len(chunk) > maximum:
                    await respond(
                        413,
                        "REQUEST_TOO_LARGE",
                        "Request body is too large.",
                        headers={"Connection": "close"},
                    )
                    return
                body.extend(chunk)
                if not message.get("more_body", False):
                    break
            if declared is not None and declared != len(body):
                raise AuthProtocolError()
            sent = False

            async def replay():
                nonlocal sent
                if not sent:
                    sent = True
                    return {"type": "http.request", "body": bytes(body), "more_body": False}
                return await receive()

            await self.app(scope, replay, guarded_send)
        except RateLimited as error:
            event(
                "authentication_throttled",
                request_id=scope["state"]["request_id"],
                code="RATE_LIMITED",
            )
            await respond(
                429,
                "RATE_LIMITED",
                "Too many requests.",
                headers={"Retry-After": str(error.retry_after)},
            )
        except AuthProtocolError, TimeoutError:
            await respond(400, "BAD_REQUEST", "Invalid request.")
        except SessionError:
            await respond(503, "AUTH_UNAVAILABLE", "Authentication service unavailable.")
