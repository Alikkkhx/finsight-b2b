"""Real authenticated dependency probes, with separate liveness and readiness."""

import asyncio
import logging
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict
from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.errors import RESPONSE_HEADERS, ErrorResponse, error_response
from app.core.logging import event
from app.db.connection import database_url
from app.storage.adapter import S3ObjectStore, StorageError
from app.workers.config import QueueCredentials

router = APIRouter(tags=["health"])


class LiveResponse(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)
    status: Literal["alive"] = "alive"


class ReadyChecks(BaseModel):
    postgresql: Literal["up"]
    redis: Literal["up"]
    s3: Literal["up"]


class ReadyResponse(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)
    status: Literal["ready"] = "ready"
    checks: ReadyChecks


def health_engine(settings: Settings) -> Engine:
    return create_engine(
        database_url("runtime", settings=settings),
        hide_parameters=True,
        pool_size=2,
        max_overflow=0,
        pool_timeout=1,
        pool_pre_ping=True,
        connect_args={
            "connect_timeout": 3,
            "options": "-c statement_timeout=1000 -c lock_timeout=1000",
        },
    )


@dataclass
class HealthResources:
    engine: Engine
    redis: Redis
    storage: S3ObjectStore


@contextmanager
def health_resources(settings: Settings):
    with ExitStack() as stack:
        engine = health_engine(settings)
        stack.callback(engine.dispose)
        provider = QueueCredentials(settings)
        provider.get_credentials()  # Validate the file without attempting a network connection.
        redis = stack.enter_context(
            Redis(
                host=settings.redis_host,
                port=settings.redis_port,
                credential_provider=provider,
                retry=Retry(NoBackoff(), 0),
                socket_connect_timeout=2,
                socket_timeout=2,
                max_connections=8,
            )
        )
        storage = stack.enter_context(S3ObjectStore(settings))
        yield HealthResources(engine, redis, storage)


def postgresql_ready(engine: Engine) -> bool:
    try:
        with engine.connect() as connection:
            return (
                connection.scalar(
                    text(
                        "SELECT current_user = 'finsight_runtime' "
                        "AND NOT rolsuper AND NOT rolbypassrls "
                        "FROM pg_roles WHERE rolname = current_user"
                    )
                )
                is True
            )
    except SQLAlchemyError:
        return False


def redis_ready(client: Redis) -> bool:
    try:
        return client.ping() is True
    except RedisError, ValueError:
        return False


def storage_ready(store: S3ObjectStore) -> bool:
    try:
        store.check()
        return True
    except StorageError:
        return False


@router.get("/health/live", response_model=LiveResponse, operation_id="health_live")
async def live() -> LiveResponse:
    return LiveResponse()


@router.get(
    "/health/ready",
    response_model=ReadyResponse,
    operation_id="health_ready",
    responses={503: {"model": ErrorResponse, "headers": RESPONSE_HEADERS}},
)
async def ready(request: Request):
    resources = request.app.state.health_resources
    names = ("postgresql", "redis", "s3")
    states = await asyncio.gather(
        run_in_threadpool(postgresql_ready, resources.engine),
        run_in_threadpool(redis_ready, resources.redis),
        run_in_threadpool(storage_ready, resources.storage),
    )
    unavailable = [f"{name}_unavailable" for name, state in zip(names, states) if not state]
    if not unavailable:
        return ReadyResponse(checks={name: "up" for name in names})
    for code in unavailable:
        event(
            "dependency_unavailable",
            level=logging.WARNING,
            request_id=request.state.request_id,
            code=code.upper(),
        )
    return error_response(
        request.state.request_id,
        503,
        "DEPENDENCY_UNAVAILABLE",
        "Required service is unavailable.",
        unavailable,
    )
