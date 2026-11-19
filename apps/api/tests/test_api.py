"""HTTP/configuration contracts; PostgreSQL integration is a separate required suite."""

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

import pytest
from app.core.config import ConfigurationError, Settings, load_settings
from app.core.logging import JsonFormatter
from app.main import create_app
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError

SENTINEL = "private-value-must-never-appear"


@pytest.fixture
def settings(tmp_path, probe_credentials):
    (tmp_path / "runtime-password").write_text("x" * 43, encoding="utf-8")
    return Settings(
        environment="test", runtime_profile="host", db_secret_dir=tmp_path, **probe_credentials
    )


@pytest.fixture
def client(settings):
    app = create_app(settings)

    class Payload(BaseModel):
        value: int

    @app.post("/_test/validate")
    def validate(payload: Payload):
        return {"value": payload.value}

    @app.get("/_test/fault")
    def fault():
        raise RuntimeError(SENTINEL)

    @app.get("/_test/reject")
    def reject():
        raise HTTPException(403, detail=SENTINEL, headers={"X-Secret": SENTINEL})

    @app.get("/_test/response", response_model=Payload)
    def bad_response():
        return {"value": SENTINEL}

    with TestClient(app) as value:
        yield value


def assert_error(response, status, code):
    assert response.status_code == status
    payload = response.json()
    assert set(payload) == {"code", "message", "request_id", "details"}
    assert payload["code"] == code
    assert payload["request_id"] == response.headers["x-request-id"]
    UUID(payload["request_id"])
    assert response.headers["cache-control"] == "no-store"
    assert SENTINEL not in response.text
    assert SENTINEL not in str(response.headers)


def test_liveness_is_independent_of_database(settings):
    # A closed local port is a real unreachable dependency, not a fake DB result.
    app = create_app(settings.model_copy(update={"db_port": 1}))
    with TestClient(app) as client:
        response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}
    UUID(response.headers["x-request-id"])


def test_unavailable_dependency_is_503(settings, monkeypatch):
    # Unit HTTP contract, not a fake production readiness path; full stack is tested in Compose.
    monkeypatch.setattr("app.health.redis_ready", lambda client: False)
    monkeypatch.setattr("app.health.storage_ready", lambda store: False)
    app = create_app(settings.model_copy(update={"db_port": 1}))
    with TestClient(app) as client:
        response = client.get("/health/ready")
    assert_error(response, 503, "DEPENDENCY_UNAVAILABLE")
    assert response.json()["details"] == [
        "postgresql_unavailable",
        "redis_unavailable",
        "s3_unavailable",
    ]


def test_readiness_reports_only_failed_dependencies(settings, monkeypatch):
    monkeypatch.setattr("app.health.postgresql_ready", lambda engine: True)
    monkeypatch.setattr("app.health.redis_ready", lambda client: False)
    monkeypatch.setattr("app.health.storage_ready", lambda store: True)
    with TestClient(create_app(settings)) as client:
        response = client.get("/health/ready")
    assert_error(response, 503, "DEPENDENCY_UNAVAILABLE")
    assert response.json()["details"] == ["redis_unavailable"]


def test_wildcard_bind_requires_explicit_compose_profile():
    assert Settings(runtime_profile="compose", api_host="0.0.0.0").api_host == "0.0.0.0"


@pytest.mark.parametrize(
    "path", ["/missing", "/docs", "/redoc", "/api/v1/auth/unsupported", "/health/live/"]
)
def test_unknown_paths_have_safe_404(client, path):
    assert_error(client.get(path), 404, "NOT_FOUND")


def test_wrong_method_has_safe_405(client):
    response = client.post("/health/live", content=SENTINEL)
    assert_error(response, 405, "METHOD_NOT_ALLOWED")
    assert response.headers["allow"] == "GET"


@pytest.mark.parametrize("path", ["/_test/fault", "/_test/response"])
def test_unhandled_failures_are_safe_500(client, path):
    assert_error(client.get(path), 500, "INTERNAL_ERROR")


def test_http_exception_detail_and_headers_are_not_replayed(client):
    assert_error(client.get("/_test/reject"), 403, "FORBIDDEN")


@pytest.mark.parametrize("content", [json.dumps({"value": SENTINEL}), '{"value": "' + SENTINEL])
def test_validation_does_not_replay_input(client, content):
    response = client.post(
        "/_test/validate", content=content, headers={"content-type": "application/json"}
    )
    assert_error(response, 422, "VALIDATION_ERROR")
    assert response.json()["details"] == []


def test_incoming_request_id_is_not_trusted(client):
    response = client.get("/missing", headers={"X-Request-ID": SENTINEL})
    assert_error(response, 404, "NOT_FOUND")


def test_concurrent_requests_have_distinct_correlation_ids(client):
    with ThreadPoolExecutor(max_workers=4) as executor:
        responses = list(executor.map(lambda _: client.get("/health/live"), range(12)))
    assert all(r.status_code == 200 for r in responses)
    assert len({r.headers["x-request-id"] for r in responses}) == 12


def test_application_logs_use_route_templates_not_raw_input(client, caplog):
    with caplog.at_level(logging.INFO, logger="finsight.api"):
        client.get("/" + SENTINEL, headers={"Authorization": "Bearer " + SENTINEL})
        client.get("/health/live?secret=" + SENTINEL)
    records = [record for record in caplog.records if record.name == "finsight.api"]
    assert records
    rendered = [JsonFormatter().format(record) for record in records]
    assert SENTINEL not in "".join(rendered)
    assert {json.loads(line)["route"] for line in rendered} == {"unmatched", "/health/live"}


def test_library_messages_and_exception_arguments_are_not_logged():
    record = logging.LogRecord("uvicorn.error", logging.ERROR, "unused", 1, SENTINEL, (), None)
    record.exc_info = (ValueError, ValueError(SENTINEL), None)
    payload = json.loads(JsonFormatter().format(record))
    assert set(payload) == {"timestamp", "level", "event"}
    assert payload["event"] == "server_event"
    assert SENTINEL not in json.dumps(payload)


def test_unstructured_library_event_is_ignored():
    record = logging.LogRecord("library", logging.ERROR, "unused", 1, SENTINEL, (), None)
    record.event = {"password": SENTINEL}
    assert SENTINEL not in JsonFormatter().format(record)


@pytest.mark.parametrize(
    "changes",
    [
        {"api_port": 0},
        {"db_port": 65536},
        {"api_host": "0.0.0.0"},
        {"environment": "production"},
        {"log_level": "DEBUG"},
    ],
)
def test_invalid_or_unsupported_configuration_is_rejected(changes):
    with pytest.raises(ValidationError):
        Settings(runtime_profile="host", **changes)


def test_invalid_environment_input_is_not_echoed(monkeypatch):
    monkeypatch.setenv("FINSIGHT_API_PORT", SENTINEL)
    with pytest.raises(ConfigurationError) as error:
        load_settings()
    assert SENTINEL not in str(error.value)


def test_missing_runtime_credentials_fail_startup(tmp_path):
    app = create_app(Settings(environment="test", db_secret_dir=tmp_path))
    assert not hasattr(app.state, "health_engine")
    with pytest.raises(ConfigurationError, match="credentials"):
        with TestClient(app):
            pytest.fail("Startup accepted missing credentials")


def test_lifespan_closes_engine(settings, caplog):
    with caplog.at_level(logging.INFO, logger="finsight.api"):
        app = create_app(settings)
        with TestClient(app):
            pool = app.state.health_engine.pool
            assert pool.checkedout() == 0
        assert pool.checkedout() == 0
        assert app.state.health_engine.pool is not pool
    assert [r.event for r in caplog.records if r.name == "finsight.api"] == [
        "api_started",
        "api_stopped",
    ]


def test_openapi_describes_only_implemented_contracts(settings):
    app = create_app(settings)
    with TestClient(app) as client:
        schema = client.get("/api/v1/openapi.json").json()
    assert set(schema["paths"]) == {
        "/health/live",
        "/health/ready",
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
    } | {f"/api/v1/auth/{name}" for name in ("csrf", "login", "refresh", "logout", "me")}
    assert schema["paths"]["/health/ready"]["get"]["responses"]["503"]["content"][
        "application/json"
    ]["schema"] == {"$ref": "#/components/schemas/ErrorResponse"}
    branches = schema["paths"]["/api/v1/branches"]
    assert set(branches) == {"get"}
    assert branches["get"]["security"] == [{"SessionCookie": []}]
    upload = schema["paths"]["/api/v1/datasets/uploads"]
    assert set(upload) == {"post"}
    operation = upload["post"]
    assert operation["security"] == [{"SessionCookie": []}]
    assert operation["requestBody"]["required"] is True
    assert operation["requestBody"]["content"] == {
        "text/csv": {"schema": {"type": "string", "format": "binary"}}
    }
    assert {
        parameter["name"]
        for parameter in operation["parameters"]
        if parameter["in"] == "header" and parameter["required"]
    } == {"Origin", "X-CSRF-Token", "Idempotency-Key"}
    assert {
        parameter["name"]: parameter["required"]
        for parameter in operation["parameters"]
        if parameter["in"] == "query"
    } == {
        "branch_id": True,
        "kind": True,
        "file_name": True,
        "dataset_id": False,
        "delimiter": False,
    }
    receipt = schema["components"]["schemas"]["UploadResponse"]
    assert {"job_id", "status_url"} <= set(receipt["required"])
    assert {"201", "409", "413", "415", "422", "503"} <= operation["responses"].keys()
    preview = schema["paths"]["/api/v1/datasets/{dataset_id}/preview"]
    assert set(preview) == {"get"}
    operation = preview["get"]
    assert operation["security"] == [{"SessionCookie": []}]
    assert {
        (parameter["in"], parameter["name"]): parameter["required"]
        for parameter in operation["parameters"]
    } == {
        ("path", "dataset_id"): True,
        ("query", "dataset_version_id"): True,
        ("query", "delimiter"): True,
    }
    assert "requestBody" not in operation
    delimiter = next(param for param in operation["parameters"] if param["name"] == "delimiter")
    assert set(delimiter["schema"]["enum"]) == {"comma", "semicolon", "tab"}
    for code in ("400", "401", "403", "404", "409", "422", "429", "503"):
        assert operation["responses"][code]["content"]["application/json"]["schema"] == {
            "$ref": "#/components/schemas/ErrorResponse"
        }
    response_ref = operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
    result_schema = schema["components"]["schemas"][response_ref.rsplit("/", 1)[1]]
    assert set(result_schema["required"]) == {
        "dataset_id",
        "dataset_version_id",
        "delimiter",
        "columns",
        "row_count",
        "rows",
        "cells_truncated",
    }
    assert {"type": "null"} in result_schema["properties"]["rows"]["anyOf"]
    for operation, method in (("access", "put"), ("deactivate", "post")):
        item = schema["paths"]["/api/v1/users/{user_id}/" + operation][method]
        assert item["security"] == [{"SessionCookie": []}]
        assert item["responses"]["404"]["content"]["application/json"]["schema"] == {
            "$ref": "#/components/schemas/ErrorResponse"
        }
        headers = {
            param["name"]: param["required"]
            for param in item["parameters"]
            if param["in"] == "header"
        }
        assert headers == {"Origin": True, "X-CSRF-Token": True}
    assert "HTTPValidationError" not in schema["components"]["schemas"]


def test_openapi_mapping_requires_explicit_versions_and_write_proof(settings):
    schema = create_app(settings).openapi()
    mapping = schema["paths"]["/api/v1/datasets/{dataset_id}/mapping"]
    assert set(mapping) == {"get", "put"}
    for operation in mapping.values():
        assert operation["security"] == [{"SessionCookie": []}]
        for code in ("401", "403", "404", "422", "503"):
            assert operation["responses"][code]["content"]["application/json"]["schema"] == {
                "$ref": "#/components/schemas/ErrorResponse"
            }
    read = mapping["get"]
    assert "requestBody" not in read
    assert {(param["in"], param["name"]): param["required"] for param in read["parameters"]} == {
        ("path", "dataset_id"): True,
        ("query", "dataset_version_id"): True,
        ("query", "mapping_version"): True,
    }
    write = mapping["put"]
    assert {(param["in"], param["name"]): param["required"] for param in write["parameters"]} == {
        ("path", "dataset_id"): True,
        ("header", "Origin"): True,
        ("header", "X-CSRF-Token"): True,
    }
    assert write["responses"]["409"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ErrorResponse"
    }
    body = write["requestBody"]
    assert body["required"] is True
    assert set(body["content"]) == {"application/json"}
    reference = body["content"]["application/json"]["schema"]["$ref"]
    request = schema["components"]["schemas"][reference.rsplit("/", 1)[1]]
    assert set(request["required"]) == {
        "dataset_version_id",
        "expected_mapping_version",
        "delimiter",
        "columns",
    }
    version = request["properties"]["expected_mapping_version"]["anyOf"]
    assert {"type": "null"} in version
    assert any(item["type"] == "integer" and item["minimum"] == 1 for item in version)


def test_openapi_job_status_only_exposes_bounded_metadata(settings):
    schema = create_app(settings).openapi()
    status = schema["paths"]["/api/v1/jobs/{job_id}"]
    assert set(status) == {"get"}
    read = status["get"]
    assert read["security"] == [{"SessionCookie": []}]
    assert "requestBody" not in read
    assert {(param["in"], param["name"]): param["required"] for param in read["parameters"]} == {
        ("path", "job_id"): True,
    }
    for code in ("401", "403", "404", "503"):
        assert read["responses"][code]["content"]["application/json"]["schema"] == {
            "$ref": "#/components/schemas/ErrorResponse"
        }
    reference = read["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
    result = schema["components"]["schemas"][reference.rsplit("/", 1)[1]]
    assert set(result["required"]) == {
        "job_id",
        "kind",
        "state",
        "dataset_version_id",
        "created_at",
        "started_at",
        "finished_at",
        "error_code",
        "attempts",
    }
    attempts = result["properties"]["attempts"]
    assert attempts["maxItems"] == 3
    item = schema["components"]["schemas"][attempts["items"]["$ref"].rsplit("/", 1)[1]]
    assert set(item["required"]) == {"ordinal", "state", "started_at", "finished_at", "error_code"}
