"""Bounded auth transport before JSON parsing; no client-controlled proxy identity."""

import asyncio
import re
import socket
from dataclasses import dataclass
from time import monotonic
from urllib.parse import parse_qsl

from starlette.concurrency import run_in_threadpool

from app.core.errors import error_response
from app.core.logging import event
from app.modules.auth.http.cookies import cookie_names
from app.modules.auth.http.limiter import RateLimited
from app.modules.auth.http.protocol import AuthProtocolError, client_address
from app.modules.auth.sessions.errors import SessionError


@dataclass(frozen=True)
class RoutePolicy:
    bucket: str
    json_limit: int = 0
    query_keys: frozenset[str] = frozenset()
    csv_body: bool = False


DIRECTORY_READ = RoutePolicy("me_ip", query_keys=frozenset({"limit", "after"}))
PREVIEW_READ = RoutePolicy("me_ip", query_keys=frozenset({"dataset_version_id", "delimiter"}))
MAPPING_READ = RoutePolicy("me_ip", query_keys=frozenset({"dataset_version_id", "mapping_version"}))
QUALITY_WRITE = RoutePolicy("me_ip", json_limit=4096)
MAPPING_WRITE = RoutePolicy("me_ip", json_limit=16384)
JOB_STATUS_READ = RoutePolicy("me_ip")
UPLOAD_QUERY = frozenset({"branch_id", "kind", "file_name", "dataset_id", "delimiter"})
CSV_CONTENT_TYPE = re.compile(
    r'text/csv(?:[ \t]*;[ \t]*charset[ \t]*=[ \t]*(?:utf-8|"utf-8"))?',
    flags=re.IGNORECASE | re.ASCII,
)

ROUTES = {
    ("GET", "/api/v1/auth/csrf"): RoutePolicy("csrf_ip"),
    ("GET", "/api/v1/auth/me"): RoutePolicy("me_ip"),
    ("POST", "/api/v1/auth/login"): RoutePolicy("login_ip", json_limit=8192),
    ("POST", "/api/v1/auth/refresh"): RoutePolicy("refresh_ip"),
    ("POST", "/api/v1/auth/logout"): RoutePolicy("logout_ip"),
    ("GET", "/api/v1/users"): DIRECTORY_READ,
    ("GET", "/api/v1/branches"): DIRECTORY_READ,
    ("POST", "/api/v1/data-releases"): RoutePolicy("me_ip", json_limit=4096),
    ("POST", "/api/v1/users"): RoutePolicy("me_ip", json_limit=65536),
    ("POST", "/api/v1/datasets/uploads"): RoutePolicy(
        "me_ip", query_keys=UPLOAD_QUERY, csv_body=True
    ),
}
STAFF_ITEM = re.compile(r"/api/v1/users/[^/]+/(access|deactivate)")
DATASET_PREVIEW = re.compile(r"/api/v1/datasets/[^/]+/preview")
DATASET_MAPPING = re.compile(r"/api/v1/datasets/[^/]+/mapping")
DATASET_QUALITY = re.compile(r"/api/v1/datasets/[^/]+/(quality|validate|import|reconcile)")
RELEASE_VALIDATION = re.compile(
    r"/api/v1/data-releases/[^/]+/(validate|validation|publish|publication)"
)
RELEASE_HEAD = re.compile(r"/api/v1/branches/[^/]+/data-release")
DATA_RELEASE = re.compile(r"/api/v1/data-releases/[^/]+")
JOB_STATUS = re.compile(r"/api/v1/jobs/[^/]+")
STAFF_WRITES = {
    ("PUT", "access"): RoutePolicy("me_ip", json_limit=65536),
    ("POST", "deactivate"): RoutePolicy("me_ip", json_limit=8192),
}


def route_policy(method: str, path: str) -> RoutePolicy | None:
    policy = ROUTES.get((method, path))
    if policy is not None:
        return policy
    # Guard every parameter spelling accepted by the API router, including invalid UUIDs.
    if method == "GET" and DATASET_PREVIEW.fullmatch(path):
        return PREVIEW_READ
    if DATASET_MAPPING.fullmatch(path):
        return {"GET": MAPPING_READ, "PUT": MAPPING_WRITE}.get(method)
    if match := DATASET_QUALITY.fullmatch(path):
        return {
            ("GET", "quality"): MAPPING_READ,
            ("POST", "validate"): QUALITY_WRITE,
            ("POST", "import"): QUALITY_WRITE,
            ("POST", "reconcile"): QUALITY_WRITE,
        }.get((method, match[1]))
    if match := RELEASE_VALIDATION.fullmatch(path):
        return {
            ("POST", "validate"): QUALITY_WRITE,
            ("POST", "publish"): QUALITY_WRITE,
            ("GET", "validation"): JOB_STATUS_READ,
            ("GET", "publication"): JOB_STATUS_READ,
        }.get((method, match[1]))
    if method == "GET" and RELEASE_HEAD.fullmatch(path):
        return JOB_STATUS_READ
    if method == "GET" and (JOB_STATUS.fullmatch(path) or DATA_RELEASE.fullmatch(path)):
        return JOB_STATUS_READ
    match = STAFF_ITEM.fullmatch(path)
    return STAFF_WRITES.get((method, match[1])) if match is not None else None


def check_query(query: bytes, allowed: frozenset[str], *, maximum: int = 256) -> None:
    if not query:
        return
    if not allowed or len(query) > maximum:
        raise AuthProtocolError()
    try:
        pairs = parse_qsl(
            query.decode("ascii"),
            keep_blank_values=True,
            strict_parsing=True,
            max_num_fields=len(allowed),
            errors="strict",
        )
    except ValueError:
        raise AuthProtocolError() from None
    keys = {key for key, _ in pairs}
    if len(keys) != len(pairs) or not keys <= allowed:
        raise AuthProtocolError()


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
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        method = scope["method"]
        policy = route_policy(method, scope["path"])
        if policy is None:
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
                if (
                    policy.csv_body
                    and message["status"] >= 400
                    and not any(name.lower() == b"connection" for name, _ in headers)
                ):
                    headers.append((b"connection", b"close"))
                message = {**message, "headers": headers}
            await send(message)

        values = {}
        for key, value in scope.get("headers", []):
            values.setdefault(key.lower(), []).append(value.decode("latin1"))
        try:
            check_query(
                scope.get("query_string", b""),
                policy.query_keys,
                maximum=4096 if policy.csv_body else 256,
            )
            if b"authorization" in values:
                raise AuthProtocolError()
            if not self.settings.auth_insecure_local and scope.get("scheme") != "https":
                await respond(403, "FORBIDDEN", "Access denied.")
                return
            origins = values.get(b"origin", [])
            if (
                len(origins) > 1
                or origins
                and origins[0] != self.settings.auth_public_origin
                or method != "GET"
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
            resources = scope["app"].state.auth_resources
            await run_in_threadpool(resources.limiter.consume, policy.bucket, peer)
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
                and (len(lengths[0]) > 10 or not lengths[0].isascii() or not lengths[0].isdigit())
            ):
                raise AuthProtocolError()
            declared = int(lengths[0]) if lengths else None
            maximum = self.settings.s3_max_object_bytes if policy.csv_body else policy.json_limit
            if declared is not None and declared > maximum:
                await respond(
                    413,
                    "REQUEST_TOO_LARGE",
                    "Request body is too large.",
                    headers={"Connection": "close"},
                )
                return
            if policy.csv_body:
                encodings = [
                    value.strip(" \t").lower() for value in values.get(b"transfer-encoding", [])
                ]
                if len(values.get(b"idempotency-key", [])) > 1 or encodings not in (
                    [],
                    ["chunked"],
                ):
                    raise AuthProtocolError()
                content_type = values.get(b"content-type", [""])[0].strip(" \t")
                if (
                    CSV_CONTENT_TYPE.fullmatch(content_type) is None
                    or b"content-encoding" in values
                ):
                    await respond(
                        415, "UNSUPPORTED_MEDIA_TYPE", "Expected an uncompressed UTF-8 CSV body."
                    )
                    return
                scope["state"]["upload_content_length"] = declared
                await self.app(scope, receive, guarded_send)
                return
            if (
                maximum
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
