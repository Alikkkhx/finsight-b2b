"""Explicit Celery registry with a system probe and durable CSV job transport."""

import logging
import os
from uuid import UUID

from celery import Celery
from celery.exceptions import Ignore
from kombu import Queue

from app.core.logging import event
from app.workers.config import QueueCredentials, queue_settings, redis_url

TASK = "finsight.system.probe.v1"
PARSE_TASK = "finsight.jobs.parse_file.v1"
QUEUE = "finsight_system_v1"
BROKER_PREFIX = "finsight_broker:"


def create_celery() -> Celery:
    settings = queue_settings()
    QueueCredentials().get_credentials()  # Fail startup before accepting work.
    app = Celery("finsight", broker=redis_url(settings, 0), backend=redis_url(settings, 1))
    app.conf.update(
        accept_content=["json"],
        result_accept_content=["json"],
        task_serializer="json",
        result_serializer="json",
        task_protocol=2,
        task_always_eager=False,
        task_queues=(Queue(QUEUE),),
        task_default_queue=QUEUE,
        task_routes={TASK: {"queue": QUEUE}, PARSE_TASK: {"queue": QUEUE}},
        task_create_missing_queues=False,
        task_publish_retry=False,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        task_acks_on_failure_or_timeout=True,
        task_soft_time_limit=5,
        task_time_limit=10,
        worker_prefetch_multiplier=1,
        worker_enable_remote_control=False,
        worker_send_task_events=False,
        task_send_sent_event=False,
        worker_hijack_root_logger=False,
        worker_redirect_stdouts=False,
        broker_connection_timeout=2,
        broker_connection_retry_on_startup=True,
        broker_connection_max_retries=10,
        broker_transport_options={
            "global_keyprefix": BROKER_PREFIX,
            "visibility_timeout": 120,
            "socket_connect_timeout": 2,
            "socket_timeout": 3,
            "health_check_interval": 5,
        },
        result_backend_transport_options={
            "global_keyprefix": "finsight_result:",
            "retry_policy": {"max_retries": 0, "timeout": 2},
        },
        result_backend_always_retry=False,
        redis_socket_connect_timeout=2,
        redis_socket_timeout=2,
        redis_retry_on_timeout=False,
        redis_max_connections=4,
        result_expires=300,
        enable_utc=True,
        timezone="UTC",
    )

    @app.task(name=TASK, bind=True, max_retries=0, shared=False, lazy=False)
    def probe(self, probe_id: str) -> dict:
        try:
            identifier = str(UUID(probe_id))
        except ValueError, TypeError, AttributeError:
            raise ValueError("Invalid probe identifier") from None
        event("probe_completed", request_id=identifier)
        return {
            "probe_id": identifier,
            "status": "completed",
            "worker": self.request.hostname,
            "worker_pid": os.getpid(),
        }

    @app.task(
        name=PARSE_TASK,
        ignore_result=True,
        max_retries=0,
        soft_time_limit=25,
        time_limit=35,
        shared=False,
        lazy=False,
    )
    def parse_file(job_id: str) -> None:
        from app.db.connection import database_engine
        from app.modules.jobs.parse import process_parse_job
        from app.storage.adapter import S3ObjectStore

        try:
            if not isinstance(job_id, str) or len(job_id) != 36:
                raise ValueError
            identifier = UUID(job_id)
            if str(identifier) != job_id:
                raise ValueError
        except ValueError:
            event("queue_failed", level=logging.WARNING, code="JOB_MESSAGE_INVALID")
            raise Ignore() from None

        try:
            # Create the clients inside the child process, without inherited sockets.
            engine = database_engine()
            try:
                with S3ObjectStore() as store:
                    process_parse_job(engine, store, identifier)
            finally:
                engine.dispose()
        except Exception:
            # PostgreSQL is authoritative. A lost execution is picked up after its
            # lease expires, including interruption by a Celery soft time limit.
            event("queue_failed", level=logging.ERROR, code="JOB_EXECUTION_DEFERRED")
            raise Ignore() from None

    app.finalize()
    for name in list(app.tasks):
        if name not in (TASK, PARSE_TASK):
            app.tasks.unregister(name)
    return app
