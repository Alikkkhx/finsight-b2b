"""Offline storage invariants; network acceptance runs separately on real S3."""

import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from app.core.config import ConfigurationError
from app.storage.adapter import ObjectKey, S3ObjectStore, StorageCode, StorageError
from app.storage.config import StorageSettings, credentials
from botocore.response import StreamingBody
from botocore.stub import ANY, Stubber
from pydantic import ValidationError


@pytest.fixture
def store(monkeypatch, tmp_path):
    path = tmp_path / "credentials.json"
    path.write_text(json.dumps({"access_key": "a" * 32, "secret_key": "b" * 43}))
    monkeypatch.setenv("FINSIGHT_S3_SECRET_FILE", str(path))
    monkeypatch.setenv("FINSIGHT_ENVIRONMENT", "test")
    monkeypatch.setenv("FINSIGHT_S3_MAX_OBJECT_BYTES", "1024")
    # Explicit file credentials must override ambient AWS credentials/proxies.
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "wrong-environment-access")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "wrong-environment-secret")
    monkeypatch.setenv("HTTPS_PROXY", "http://unexpected-proxy:9999")
    with S3ObjectStore() as value:
        yield value


def test_configuration_is_explicit_and_bounded(store):
    client = store._client
    assert client._request_signer._credentials.access_key == "a" * 32
    assert "b" * 43 not in repr(credentials(store.settings))
    assert client.meta.config.retries["total_max_attempts"] == 1
    assert client.meta.config.connect_timeout == 2
    assert client.meta.config.read_timeout == 3
    assert client.meta.config.proxies == {}
    assert client.meta.config.s3["addressing_style"] == "path"
    with pytest.raises(ValidationError):
        StorageSettings(s3_endpoint="http://169.254.169.254")
    with pytest.raises(ValidationError):
        StorageSettings(environment="production")
    with pytest.raises(ValidationError):
        StorageSettings(s3_max_object_bytes=25 * 1024 * 1024 + 1)
    with pytest.raises(StorageError) as failure:
        store._guard_endpoint(SimpleNamespace(url="https://untrusted.example/file"))
    assert failure.value.code == StorageCode.ENDPOINT


@pytest.mark.parametrize("value", ["../private", "/file", "system/probes/../x", "https://host/x"])
def test_untrusted_object_paths_are_rejected(value):
    with pytest.raises(StorageError) as failure:
        ObjectKey(value)
    assert failure.value.code == StorageCode.INVALID_KEY


def test_generated_keys_have_server_tenant_namespace():
    organization = uuid4()
    first = ObjectKey.for_organization(organization)
    second = ObjectKey.for_organization(organization)
    assert first != second
    assert first.value.startswith(f"organizations/{organization}/objects/")
    assert ObjectKey(first.value) == first
    assert ObjectKey.probe().value.startswith("system/probes/")


def test_invalid_file_credentials_fail_without_raw_input(monkeypatch, tmp_path):
    path = tmp_path / "credentials.json"
    monkeypatch.setenv("FINSIGHT_S3_SECRET_FILE", str(path))
    for data in (None, b"not-json-secret", b'{"access_key":"secret-input"}', b"\xff"):
        if data is not None:
            path.write_bytes(data)
        with pytest.raises(ConfigurationError) as failure:
            credentials(StorageSettings())
        assert "secret-input" not in str(failure.value)


def test_put_is_bounded_and_sends_integrity_metadata(store):
    key = ObjectKey.probe()
    payload = b"independent test bytes"
    with Stubber(store._client) as stub:
        stub.add_response(
            "put_object",
            {},
            {
                "Bucket": "finsight-private",
                "Key": key.value,
                "Body": ANY,
                "ContentLength": len(payload),
                "ContentMD5": ANY,
                "ContentType": "text/csv",
                "Metadata": {"sha256": hashlib.sha256(payload).hexdigest()},
                "IfNoneMatch": "*",
            },
        )
        info = store.put(key, io.BytesIO(payload), content_type="text/csv")
        assert info.size == len(payload)
        assert info.sha256 == hashlib.sha256(payload).hexdigest()
        stub.assert_no_pending_responses()
        with pytest.raises(StorageError) as failure:
            store.put(key, io.BytesIO(b"x" * 1025))
        assert failure.value.code == StorageCode.TOO_LARGE
        with pytest.raises(StorageError) as failure:
            store.put(key, io.BytesIO(payload), content_type="text/html")
        assert failure.value.code == StorageCode.INVALID_CONTENT_TYPE


@pytest.mark.parametrize("corrupt", [False, True])
def test_get_verifies_before_exposing_content(store, corrupt):
    key = ObjectKey.probe()
    payload = b"stored content"
    raw_stream = io.BytesIO(payload)
    body = StreamingBody(raw_stream, len(payload))
    response = {
        "Body": body,
        "ContentLength": len(payload),
        "ContentType": "text/csv",
        "Metadata": {"sha256": "0" * 64 if corrupt else hashlib.sha256(payload).hexdigest()},
    }
    with Stubber(store._client) as stub:
        stub.add_response("get_object", response, {"Bucket": "finsight-private", "Key": key.value})
        output = io.BytesIO()
        if corrupt:
            with pytest.raises(StorageError) as failure:
                store.get(key, output)
            assert failure.value.code == StorageCode.INTEGRITY
            assert output.getvalue() == b""
        else:
            assert store.get(key, output).size == len(payload)
            assert output.getvalue() == payload
    assert raw_stream.closed


def test_get_deadline_does_not_expose_partial_content_and_closes_body(store, monkeypatch):
    ticks = iter((1.0, 2.0))
    monkeypatch.setattr("app.storage.adapter.monotonic", lambda: next(ticks))
    payload = b"stored content"
    stream = io.BytesIO(payload)
    with Stubber(store._client) as stub:
        stub.add_response(
            "get_object",
            {
                "Body": StreamingBody(stream, len(payload)),
                "ContentLength": len(payload),
                "ContentType": "text/csv",
                "Metadata": {"sha256": hashlib.sha256(payload).hexdigest()},
            },
        )
        output = io.BytesIO()
        with pytest.raises(StorageError) as failure:
            store.get(ObjectKey.probe(), output, deadline=2.0)
        assert failure.value.code == StorageCode.TIMEOUT
        assert output.getvalue() == b""
    assert stream.closed


@pytest.mark.parametrize(
    ("size", "metadata", "expected"),
    [(1025, {"sha256": "0" * 64}, StorageCode.TOO_LARGE), (1, {}, StorageCode.INTEGRITY)],
)
def test_get_rejects_invalid_metadata_before_writing(store, size, metadata, expected):
    raw_stream = io.BytesIO(b"x")
    with Stubber(store._client) as stub:
        stub.add_response(
            "get_object",
            {
                "Body": StreamingBody(raw_stream, 1),
                "ContentLength": size,
                "ContentType": "text/csv",
                "Metadata": metadata,
            },
        )
        output = io.BytesIO()
        with pytest.raises(StorageError) as failure:
            store.get(ObjectKey.probe(), output)
        assert failure.value.code == expected
        assert output.getvalue() == b""
    assert raw_stream.closed


@pytest.mark.parametrize(
    ("code", "status", "expected"),
    [
        ("AccessDenied", 403, StorageCode.ACCESS_DENIED),
        ("NoSuchKey", 404, StorageCode.NOT_FOUND),
        ("PreconditionFailed", 412, StorageCode.EXISTS),
        ("InternalError", 500, StorageCode.UNAVAILABLE),
    ],
)
def test_s3_errors_are_safe_and_typed(store, code, status, expected):
    with Stubber(store._client) as stub:
        stub.add_client_error("head_object", code, "confidential-error-input", status)
        with pytest.raises(StorageError) as failure:
            store.head(ObjectKey.probe())
        assert failure.value.code == expected
        assert "confidential" not in str(failure.value)


def test_storage_setup_is_idempotent_and_detects_drift(tmp_path):
    script = Path(__file__).resolve().parents[3] / "scripts/init_local_storage.py"
    spec = importlib.util.spec_from_file_location("init_local_storage", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    directory = tmp_path / "private"
    try:
        module.initialize(directory)
        initial = {path.name: path.read_bytes() for path in directory.iterdir()}
        module.initialize(directory)
        assert {path.name: path.read_bytes() for path in directory.iterdir()} == initial
        config = json.loads(initial["s3.json"])
        identity = config["identities"][0]
        assert identity["actions"] == [
            "Read:finsight-private",
            "Write:finsight-private",
            "List:finsight-private",
        ]
        assert len(config["identities"]) == 1
        if os.name != "nt":
            assert directory.stat().st_mode & 0o077 == 0
        path = directory / "s3.json"
        path.chmod(0o600)
        path.write_text("{}")
        with pytest.raises(ValueError, match="not overwritten"):
            module.initialize(directory)
        assert path.read_text() == "{}"
    finally:
        for path in directory.glob("*"):
            path.chmod(0o600)
