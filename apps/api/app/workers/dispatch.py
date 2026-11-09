"""Poll durable outbox work and publish bounded Celery notifications."""

import logging
from collections.abc import Callable
from signal import SIGINT, SIGTERM, signal
from time import sleep
from uuid import UUID

from celery import Celery
from kombu.exceptions import OperationalError
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.logging import event
from app.db.connection import database_engine
from app.db.tenant import tenant_transaction
from app.workers.application import BROKER_PREFIX, PARSE_TASK, QUEUE, create_celery
from app.workers.config import broker_client

_BROKER_QUEUE_LIMIT = 16
_PUBLISH_LOCK_NAMESPACE = 0x464A4F42  # FJOB; dedicated to Redis publication capacity checks.


class DispatchConflict(RuntimeError):
    """The dispatch transaction must roll back and let the durable schedule retry."""


def _dispatch_one(
    engine: Engine, app: Celery, broker: Redis, job_id: UUID, organization_id: UUID
) -> bool:
    params = {"job_id": job_id}
    with tenant_transaction(engine, organization_id) as connection:
        connection.execute(text("SET LOCAL statement_timeout = '5s'"))
        connection.execute(text("SET LOCAL idle_in_transaction_session_timeout = '12s'"))
        if connection.scalar(text("SELECT app.expire_parse_job(:job_id)"), params):
            return True
        if not connection.scalar(text("SELECT app.lock_job_dispatch(:job_id)"), params):
            return True

        # Serialize the depth check with other dispatchers. Redis expires messages
        # on consumption, so broker TTL alone would allow a stopped worker to fill it.
        if not connection.scalar(
            text("SELECT pg_try_advisory_xact_lock(:namespace, 1)"),
            {"namespace": _PUBLISH_LOCK_NAMESPACE},
        ):
            return True

        published = False
        try:
            if broker.llen(BROKER_PREFIX + QUEUE) < _BROKER_QUEUE_LIMIT:
                app.tasks[PARSE_TASK].apply_async(
                    args=[str(job_id)], priority=0, expires=30, retry=False
                )
                published = True
        except OperationalError, RedisError, OSError:
            event("queue_failed", level=logging.WARNING, code="JOB_PUBLISH_UNAVAILABLE")
        # If the broker accepted a message and this transaction fails, the unchanged
        # wake-up record makes it eligible again. The worker fences duplicate claims.
        if not connection.scalar(
            text("SELECT app.mark_job_dispatch(:job_id, :published)"),
            params | {"published": published},
        ):
            raise DispatchConflict("Job dispatch lost its database reservation")
        return published


def dispatch_cycle(
    engine: Engine, app: Celery, broker: Redis, should_stop: Callable[[], bool]
) -> None:
    with engine.begin() as connection:
        connection.execute(text("SET LOCAL statement_timeout = '5s'"))
        routes = connection.execute(
            text("SELECT job_id, organization_id FROM app.due_job_routes()")
        ).all()
    for job_id, organization_id in routes:
        if should_stop():
            break
        try:
            if not _dispatch_one(engine, app, broker, job_id, organization_id):
                break
        except SQLAlchemyError, DispatchConflict:
            # A locked or failed route must not block other organizations.
            event("queue_failed", level=logging.WARNING, code="JOB_ROUTE_UNAVAILABLE")


def run_dispatcher() -> None:
    stopping = False

    def request_stop(signum, frame):
        nonlocal stopping
        stopping = True

    signal(SIGINT, request_stop)
    signal(SIGTERM, request_stop)
    engine = database_engine()
    try:
        with create_celery() as app, broker_client() as broker:
            event("job_dispatcher_started")
            while not stopping:
                try:
                    dispatch_cycle(engine, app, broker, lambda: stopping)
                except SQLAlchemyError:
                    event("queue_failed", level=logging.WARNING, code="JOB_DISPATCH_UNAVAILABLE")
                if not stopping:
                    sleep(1)
    finally:
        engine.dispose()
        event("job_dispatcher_stopped")
