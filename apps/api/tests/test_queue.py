"""Queue configuration boundaries without substituting real integration checks."""

import importlib.util
import json
import logging
import os
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from app.core.config import ConfigurationError
from app.core.logging import JsonFormatter, event
from app.workers.application import BROKER_PREFIX, PARSE_TASK, QUEUE, TASK, create_celery
from app.workers.config import QueueCredentials, QueueSettings, redis_url
from app.workers.dispatch import _dispatch_one
from app.workers.probe import ProbeResult, await_probe
from kombu.exceptions import ContentDisallowed
from kombu.serialization import loads, prepare_accept_content
from pydantic import ValidationError
from redis.exceptions import AuthenticationError
from redis.exceptions import ConnectionError as RedisConnectionError


@pytest.fixture
def queue_secret(monkeypatch, tmp_path):
    path = tmp_path / "queue-password"
    path.write_text("a" * 43, encoding="utf-8")
    monkeypatch.setenv("FINSIGHT_QUEUE_SECRET_FILE", str(path))
    monkeypatch.setenv("FINSIGHT_ENVIRONMENT", "test")
    monkeypatch.setenv("FINSIGHT_REDIS_HOST", "127.0.0.1")
    yield path


def test_credentials_are_not_in_configuration_or_urls(queue_secret):
    with create_celery() as app:
        assert "a" * 43 not in repr(app.conf)
        assert "a" * 43 not in redis_url(QueueSettings(), 0)
        assert QueueCredentials().get_credentials() == ("finsight_queue", "a" * 43)
        assert app.backend.connparams.get("password") is None
        assert isinstance(app.backend.connparams["credential_provider"], QueueCredentials)


def test_json_only_fixed_task_queue_and_finite_limits(queue_secret):
    with create_celery() as app:
        assert set(app.tasks) == {TASK, PARSE_TASK}
        parse = app.tasks[PARSE_TASK]
        assert parse.ignore_result and parse.max_retries == 0
        assert 0 < parse.soft_time_limit < parse.time_limit < 45
        assert app.conf.task_routes[PARSE_TASK] == {"queue": QUEUE}
        assert app.conf.task_default_queue == QUEUE
        assert app.conf.task_create_missing_queues is False
        assert app.conf.task_always_eager is False
        assert app.conf.worker_enable_remote_control is False
        assert 0 < app.conf.task_soft_time_limit < app.conf.task_time_limit < 120
        assert app.conf.worker_prefetch_multiplier == 1
        assert app.conf.task_publish_retry is False
        assert app.conf.result_expires <= 300
        assert app.conf.task_serializer == "json"
        assert app.conf.result_serializer == "json"
        assert app.conf.result_accept_content == ["json"]
        with pytest.raises(ContentDisallowed):
            loads(
                b"never deserialize pickle",
                content_type="application/x-python-serialize",
                content_encoding="binary",
                accept=prepare_accept_content(app.conf.accept_content),
            )


@pytest.mark.parametrize(("depth", "published"), [(15, True), (16, False)])
def test_dispatch_caps_pending_messages_and_publishes_only_job_id(monkeypatch, depth, published):
    job_id, organization_id = uuid4(), uuid4()
    connection = Mock()
    connection.scalar.side_effect = [False, True, True, True]
    monkeypatch.setattr(
        "app.workers.dispatch.tenant_transaction",
        lambda engine, tenant: nullcontext(connection),
    )
    task = Mock()
    app = SimpleNamespace(tasks={PARSE_TASK: task})
    broker = Mock()
    broker.llen.return_value = depth

    assert _dispatch_one(Mock(), app, broker, job_id, organization_id) is published
    broker.llen.assert_called_once_with(BROKER_PREFIX + QUEUE)
    assert connection.scalar.call_args.args[1] == {"job_id": job_id, "published": published}
    if published:
        task.apply_async.assert_called_once_with(
            args=[str(job_id)], priority=0, expires=30, retry=False
        )
    else:
        task.apply_async.assert_not_called()


@pytest.mark.parametrize("host", ["bank.example", "redis://private:secret@host", "0.0.0.0"])
def test_unsupported_hosts_fail(host):
    with pytest.raises(ValidationError):
        QueueSettings(redis_host=host)


def test_missing_or_invalid_secret_fails_without_exposing_input(monkeypatch, tmp_path):
    path = tmp_path / "queue-password"
    monkeypatch.setenv("FINSIGHT_QUEUE_SECRET_FILE", str(path))
    with pytest.raises(ConfigurationError, match="missing or unreadable"):
        QueueCredentials().get_credentials()
    path.write_text("sensitive-invalid", encoding="utf-8")
    with pytest.raises(ConfigurationError) as failure:
        QueueCredentials().get_credentials()
    assert "sensitive-invalid" not in str(failure.value)


def test_result_is_strict_and_does_not_accept_unknown_fields():
    with pytest.raises(ValidationError):
        ProbeResult.model_validate(
            {"probe_id": str(uuid4()), "status": "completed", "worker": "fake", "worker_pid": 1}
        )


def test_poll_recovers_from_stale_connection_without_republishing():
    identifier = str(uuid4())
    backend = Mock()
    backend.get_task_meta.side_effect = [
        RedisConnectionError("private transport detail"),
        {
            "status": "SUCCESS",
            "result": {
                "probe_id": identifier,
                "status": "completed",
                "worker": "finsight@test",
                "worker_pid": 2,
            },
        },
    ]
    result = await_probe(SimpleNamespace(backend=backend), identifier, timeout=2)
    assert result.probe_id == identifier
    assert backend.get_task_meta.call_count == 2


def test_poll_does_not_retry_bad_credentials():
    backend = Mock()
    backend.get_task_meta.side_effect = AuthenticationError("wrong credentials")
    with pytest.raises(AuthenticationError):
        await_probe(SimpleNamespace(backend=backend), str(uuid4()), timeout=2)
    assert backend.get_task_meta.call_count == 1


def test_worker_logs_keep_only_approved_metadata(caplog):
    with caplog.at_level(logging.INFO):
        event("probe_completed", request_id="test-id", payload="private-body")
    value = json.loads(JsonFormatter().format(caplog.records[-1]))
    assert value["event"] == "probe_completed"
    assert "private-body" not in json.dumps(value)


def test_secret_setup_is_idempotent_and_detects_acl_drift(tmp_path):
    script = Path(__file__).resolve().parents[3] / "scripts/init_local_queue.py"
    spec = importlib.util.spec_from_file_location("init_local_queue", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    directory = tmp_path / "private"
    try:
        module.initialize(directory)
        initial = {p.name: p.read_bytes() for p in directory.iterdir()}
        module.initialize(directory)
        assert {p.name: p.read_bytes() for p in directory.iterdir()} == initial
        assert b"user default off" in initial["users.acl"]
        assert initial["queue-password"].strip() not in initial["users.acl"]
        acl = directory / "users.acl"
        acl.chmod(0o600)
        acl.write_text("invalid ACL", encoding="utf-8")
        with pytest.raises(ValueError, match="not overwritten"):
            module.initialize(directory)
        assert acl.read_text(encoding="utf-8") == "invalid ACL"
        if os.name != "nt":
            assert directory.stat().st_mode & 0o077 == 0
    finally:
        for file in directory.glob("*"):
            file.chmod(0o600)
