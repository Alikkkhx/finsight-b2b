"""Schema export is deterministic and independent of runtime services/secrets."""

import json

import pytest
from app.export_openapi import ExportSettings, export_schema
from app.main import create_app
from fastapi.testclient import TestClient
from pydantic import ValidationError


def test_export_ignores_operator_environment_and_absent_secrets(monkeypatch, tmp_path):
    expected = export_schema()
    monkeypatch.setenv("FINSIGHT_ENVIRONMENT", "production")
    monkeypatch.setenv("FINSIGHT_API_PORT", "private-invalid-port")
    monkeypatch.setenv("FINSIGHT_DB_PORT", "private-invalid-port")
    monkeypatch.setenv("FINSIGHT_DB_SECRET_DIR", str(tmp_path / "absent"))
    assert export_schema() == expected
    assert "private-invalid-port" not in expected
    assert str(tmp_path) not in expected
    assert not (tmp_path / "absent").exists()


def test_export_is_canonical_and_repeatable():
    exported = export_schema()
    assert export_schema() == exported
    assert (
        exported
        == json.dumps(json.loads(exported), ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    )
    assert "\r" not in exported


def test_export_settings_still_validate_inputs():
    with pytest.raises(ValidationError):
        ExportSettings(environment="production")


def test_serialized_output_fields_and_headers_are_documented():
    schema = json.loads(export_schema())
    definitions = schema["components"]["schemas"]
    assert set(definitions["LiveResponse"]["required"]) == {"status"}
    assert set(definitions["ReadyResponse"]["required"]) == {"status", "checks"}
    assert definitions["ReadyChecks"]["required"] == ["postgresql", "redis", "s3"]
    assert set(definitions["ErrorResponse"]["required"]) == {
        "code",
        "message",
        "request_id",
        "details",
    }
    for path in ("/health/live", "/health/ready"):
        for response in schema["paths"][path]["get"]["responses"].values():
            assert response["headers"]["X-Request-ID"]["schema"]["format"] == "uuid"
            assert response["headers"]["Cache-Control"]["schema"]["const"] == "no-store"


def test_export_matches_the_served_schema(tmp_path, probe_credentials):
    (tmp_path / "runtime-password").write_text("x" * 43, encoding="utf-8")
    app = create_app(
        ExportSettings(environment="test", db_secret_dir=tmp_path, **probe_credentials)
    )
    with TestClient(app) as client:
        assert client.get("/api/v1/openapi.json").json() == json.loads(export_schema())
