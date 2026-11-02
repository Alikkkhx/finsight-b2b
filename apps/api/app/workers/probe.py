"""Real queue round-trip with bounded polling; PENDING is never success."""

import time
from uuid import uuid4

from celery import Celery
from pydantic import BaseModel, ConfigDict, Field
from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import AuthenticationError
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError
from redis.retry import Retry

from app.workers.application import TASK
from app.workers.config import QueueCredentials, queue_settings


class ProbeResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    probe_id: str
    status: str = Field(pattern="^completed$")
    worker: str = Field(pattern=r"^finsight@[a-zA-Z0-9_.-]{1,128}$")
    worker_pid: int = Field(gt=0)


def broker_check() -> None:
    settings = queue_settings()
    with Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        credential_provider=QueueCredentials(),
        retry=Retry(NoBackoff(), 0),
        socket_connect_timeout=2,
        socket_timeout=2,
    ) as client:
        if client.ping() is not True:
            raise RuntimeError("Redis authentication probe failed")


def submit_probe(app: Celery):
    identifier = str(uuid4())
    return identifier, app.tasks[TASK].apply_async(
        args=[identifier], task_id=identifier, expires=120, retry=False
    )


def await_probe(app: Celery, identifier: str, *, timeout: float) -> ProbeResult:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            metadata = app.backend.get_task_meta(identifier)
        except AuthenticationError:
            raise
        except RedisConnectionError, RedisTimeoutError:
            app.backend.client.connection_pool.disconnect()
            time.sleep(0.2)
            continue
        if metadata["status"] == "SUCCESS":
            result = ProbeResult.model_validate(metadata["result"])
            if result.probe_id != identifier:
                raise ValueError("Probe result does not match submission")
            app.backend.forget(identifier)
            return result
        if metadata["status"] in ("FAILURE", "REVOKED"):
            raise RuntimeError("Probe execution failed")
        time.sleep(0.2)
    raise TimeoutError("Probe result not observed before deadline")
