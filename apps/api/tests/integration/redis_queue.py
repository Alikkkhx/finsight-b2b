"""Explicit Linux live suite: real Redis/worker required, never silently skipped."""

import time
from uuid import uuid4

import pytest
from app.workers.application import create_celery
from app.workers.config import QueueCredentials, queue_settings
from app.workers.probe import ProbeResult, broker_check, submit_probe
from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import (
    AuthenticationError,
    ConnectionError,
    NoPermissionError,
    RedisError,
    ResponseError,
)
from redis.retry import Retry


def client(**overrides):
    settings = queue_settings()
    return Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        socket_connect_timeout=2,
        socket_timeout=2,
        retry=Retry(NoBackoff(), 0),
        **overrides,
    )


@pytest.fixture(autouse=True)
def required_queue():
    try:
        broker_check()
    except Exception:
        pytest.fail("Redis unavailable; start the owned dev queue and credentials", pytrace=False)


def test_unauthenticated_and_wrong_password_are_denied():
    with client() as connection, pytest.raises(AuthenticationError):
        connection.ping()
    with (
        client(username="finsight_queue", password="incorrect-test-password") as connection,
        pytest.raises(AuthenticationError),
    ):
        connection.ping()


def test_queue_role_has_no_admin_or_other_key_access():
    with client(credential_provider=QueueCredentials()) as connection:
        for command in (
            ("CONFIG", "GET", "*"),
            ("ACL", "LIST"),
            ("FLUSHALL",),
            ("SET", "outside_queue_scope", "test"),
        ):
            with pytest.raises(NoPermissionError):
                connection.execute_command(*command)


def test_round_trip_is_real_and_result_expires():
    with create_celery() as app:
        identifier, _ = submit_probe(app)
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                metadata = app.backend.get_task_meta(identifier)
                if metadata["status"] == "SUCCESS":
                    result = ProbeResult.model_validate(metadata["result"])
                    assert result.probe_id == identifier
                    assert (
                        0 < app.backend.client.ttl(app.backend.get_key_for_task(identifier)) <= 300
                    )
                    return
                time.sleep(0.2)
            pytest.fail("No real worker result observed", pytrace=False)
        except RedisError:
            pytest.fail("Queue transport failed", pytrace=False)
        finally:
            app.backend.forget(identifier)


def test_oversized_redis_request_is_rejected():
    key = "finsight_broker:oversize_" + uuid4().hex
    with (
        client(credential_provider=QueueCredentials()) as connection,
        client(credential_provider=QueueCredentials()) as verification,
    ):
        try:
            with pytest.raises((ConnectionError, ResponseError)):
                connection.set(key, b"x" * (1024 * 1024 + 1))
            # A protocol error may close the writer socket: verify independently.
            assert verification.ping() is True
            assert verification.exists(key) == 0
        finally:
            verification.delete(key)
