"""Readiness and served contracts over actual private-network HTTP, never mocks."""

import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, build_opener
from uuid import UUID

import pytest

STATE = os.environ.get("FINSIGHT_SMOKE_STATE")
assert STATE in ("up", "db-down", "redis-down", "s3-down", "api-down"), (
    "Set an explicit owned stack state"
)
OPENER = build_opener(ProxyHandler({}))


def request(path):
    try:
        response = OPENER.open("http://api:8000" + path, timeout=8)
    except HTTPError as error:
        response = error
    with response:
        return response.status, response.headers, json.load(response)


def test_actual_readiness_and_correlation():
    if STATE == "api-down":
        with pytest.raises((URLError, TimeoutError)):
            request("/health/live")
        return
    status, headers, body = request("/health/live")
    assert status == 200 and body == {"status": "alive"}
    UUID(headers["x-request-id"])
    status, headers, body = request("/health/ready")
    assert headers["cache-control"] == "no-store"
    UUID(headers["x-request-id"])
    if STATE == "up":
        assert status == 200
        assert body == {
            "status": "ready",
            "checks": {"postgresql": "up", "redis": "up", "s3": "up"},
        }
    else:
        assert status == 503
        failed = {"db-down": "postgresql", "redis-down": "redis", "s3-down": "s3"}[STATE]
        assert body["code"] == "DEPENDENCY_UNAVAILABLE"
        assert body["request_id"] == headers["x-request-id"]
        assert body["details"] == [failed + "_unavailable"]
        assert set(body) == {"code", "message", "request_id", "details"}


def test_served_schema_matches_generated_snapshot():
    if STATE == "api-down":
        with pytest.raises((URLError, TimeoutError)):
            request("/api/v1/openapi.json")
        return
    status, _, schema = request("/api/v1/openapi.json")
    assert status == 200
    snapshot = Path(__file__).resolve().parents[4] / "packages/contracts/openapi.json"
    assert schema == json.loads(snapshot.read_text())
    assert set(schema["paths"]) == {
        "/health/live",
        "/health/ready",
        "/api/v1/auth/csrf",
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
        "/api/v1/auth/logout",
        "/api/v1/auth/me",
        "/api/v1/branches",
        "/api/v1/datasets/uploads",
        "/api/v1/datasets/{dataset_id}/mapping",
        "/api/v1/datasets/{dataset_id}/import",
        "/api/v1/datasets/{dataset_id}/quality",
        "/api/v1/datasets/{dataset_id}/reconcile",
        "/api/v1/data-releases",
        "/api/v1/data-releases/{release_id}",
        "/api/v1/data-releases/{release_id}/validate",
        "/api/v1/data-releases/{release_id}/validation",
        "/api/v1/data-releases/{release_id}/publish",
        "/api/v1/data-releases/{release_id}/publication",
        "/api/v1/branches/{branch_id}/data-release",
        "/api/v1/datasets/{dataset_id}/validate",
        "/api/v1/datasets/{dataset_id}/preview",
        "/api/v1/jobs/{job_id}",
        "/api/v1/users",
        "/api/v1/users/{user_id}/access",
        "/api/v1/users/{user_id}/deactivate",
    }
