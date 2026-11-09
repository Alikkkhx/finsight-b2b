"""ASGI boundary cases with controlled time, before JSON allocation or credential checks."""

import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest
from app.core.config import Settings
from app.modules.auth.http.middleware import AuthTransportMiddleware


def exchange(
    monkeypatch,
    headers,
    chunks,
    times=None,
    *,
    method="POST",
    path="/api/v1/auth/login",
    query=b"",
    origin=b"https://bank.example",
):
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
        "method": method,
        "path": path,
        "scheme": "https",
        "query_string": query,
        "client": ("198.51.100.27", 1000),
        "state": {"request_id": str(uuid4())},
        "headers": ([(b"origin", origin)] if origin is not None else [])
        + [(b"content-type", b"application/json")]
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


def test_staff_put_requires_origin_even_for_noncanonical_private_path(monkeypatch):
    status, reads = exchange(
        monkeypatch,
        [],
        [],
        method="PUT",
        path=f"/api/v1/users/{uuid4().hex}/access",
        origin=None,
    )
    assert status == 403 and reads == 0


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        (b"limit=25&after=12345678-1234-1234-1234-123456789abc", 204),
        (b"limit=25&limit=100", 400),
        (b"limit=25&organization_id=other", 400),
        (b"after=" + b"x" * 256, 400),
    ],
)
@pytest.mark.parametrize("path", ["/api/v1/users", "/api/v1/branches"])
def test_directory_query_is_bounded_and_allowlisted(monkeypatch, query, expected, path):
    status, _ = exchange(
        monkeypatch,
        [],
        [{"type": "http.request", "body": b"", "more_body": False}],
        method="GET",
        path=path,
        query=query,
        origin=None,
    )
    assert status == expected


@pytest.mark.parametrize(("size", "expected"), [(65536, 204), (65537, 413)])
def test_staff_write_has_bounded_json_before_decode(monkeypatch, size, expected):
    status, reads = exchange(
        monkeypatch,
        [],
        [{"type": "http.request", "body": b"x" * size, "more_body": False}],
        method="PUT",
        path=f"/api/v1/users/{uuid4()}/access",
    )
    assert status == expected and reads == 1
