"""Request correlation and a safe boundary around unhandled application errors."""

import logging
from time import perf_counter
from uuid import uuid4

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_response
from app.core.logging import event


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = str(uuid4())
        scope.setdefault("state", {})["request_id"] = request_id
        started = perf_counter()
        response_started = False
        status_code = 500

        async def send_with_context(message: Message) -> None:
            nonlocal response_started, status_code
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message["status"]
                headers = [
                    (k, v)
                    for k, v in message.get("headers", [])
                    if k.lower() not in (b"x-request-id", b"cache-control")
                ]
                message = {
                    **message,
                    "headers": headers
                    + [
                        (b"x-request-id", request_id.encode("ascii")),
                        (b"cache-control", b"no-store"),
                    ],
                }
            await send(message)

        try:
            await self.app(scope, receive, send_with_context)
        except Exception:
            event(
                "request_failed", level=logging.ERROR, request_id=request_id, code="INTERNAL_ERROR"
            )
            if response_started:
                raise RuntimeError("Response could not be completed") from None
            response = error_response(request_id, 500, "INTERNAL_ERROR", "Internal server error.")
            await response(scope, receive, send_with_context)
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            method = scope.get("method", "")
            event(
                "http_request",
                request_id=request_id,
                method=method
                if method in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
                else "OTHER",
                route=route,
                status_code=status_code,
                duration_ms=round((perf_counter() - started) * 1000, 2),
            )
