"""ASGI boundary cases with controlled time, before JSON allocation or credential checks."""

import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest
from app.core.config import Settings
from app.modules.auth.http.middleware import AuthTransportMiddleware


def exchange(monkeypatch, headers, chunks, times=None):
    messages, consumed = [], []
    if times:
        clock = iter(times)
        monkeypatch.setattr("app.modules.auth.http.middleware.monotonic", lambda: next(clock))

    class Admission:
        def consume(self, *args):
            pass  # Protocol unit seam only; real durable budgets have PostgreSQL tests.

    async def downstream(scope, receive, send):
        await receive()
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def receive():
        consumed.append(True)
        return chunks.pop(0)

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/auth/login",
        "scheme": "https",
        "query_string": b"",
        "client": ("198.51.100.27", 1000),
        "state": {"request_id": str(uuid4())},
        "headers": [(b"origin", b"https://bank.example"), (b"content-type", b"application/json")]
        + headers,
        "app": SimpleNamespace(
            state=SimpleNamespace(auth_resources=SimpleNamespace(limiter=Admission()))
        ),
    }
    middleware = AuthTransportMiddleware(
        downstream, Settings(auth_public_origin="https://bank.example")
    )
    asyncio.run(middleware(scope, receive, send))
    return messages[0]["status"], len(consumed)


def test_body_deadline_is_absolute_even_when_chunks_keep_arriving(monkeypatch):
    status, reads = exchange(
        monkeypatch,
        [],
        [
            {"type": "http.request", "body": b"a", "more_body": True},
            {"type": "http.request", "body": b"b", "more_body": False},
        ],
        times=[0, 1, 6],
    )
    assert status == 400 and reads == 1


@pytest.mark.parametrize(
    "headers",
    [
        [(b"content-length", b"1"), (b"content-length", b"1")],
        [(b"content-length", b"1"), (b"transfer-encoding", b"chunked")],
        [(b"content-type", b"application/json")],
        [(b"x-csrf-token", b"a"), (b"x-csrf-token", b"b")],
    ],
)
def test_ambiguous_framing_is_rejected_before_body_read(monkeypatch, headers):
    status, reads = exchange(monkeypatch, headers, [])
    assert status == 400 and reads == 0


def test_chunked_body_is_bounded_without_trusting_content_length(monkeypatch):
    status, reads = exchange(
        monkeypatch,
        [],
        [
            {"type": "http.request", "body": b"x" * 8193, "more_body": True},
        ],
    )
    assert status == 413 and reads == 1
