"""Supported Linux worker and bounded diagnostic CLI, with safe JSON logs/output."""

import argparse
import json
import logging
import os
import socket
from uuid import UUID

from celery import signals
from redis.exceptions import AuthenticationError

from app.core.config import ConfigurationError
from app.core.logging import configure_logging, event
from app.db.connection import database_url
from app.storage.config import credentials, storage_settings
from app.workers.application import QUEUE, create_celery
from app.workers.dispatch import run_dispatcher
from app.workers.probe import await_probe, broker_check, submit_probe


@signals.setup_logging.connect
def safe_logging(**kwargs):
    configure_logging("INFO")


@signals.worker_ready.connect
def ready(**kwargs):
    event("worker_started")


@signals.worker_shutdown.connect
def stopped(**kwargs):
    event("worker_stopped")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=("worker", "dispatch", "probe", "health", "broker-check", "submit", "wait"),
    )
    parser.add_argument("--timeout", type=float, default=8)
    parser.add_argument("--probe-id")
    args = parser.parse_args()
    if not 1 <= args.timeout <= 30:
        parser.error("timeout must be between 1 and 30 seconds")
    configure_logging("INFO")
    if args.command == "worker" and os.name == "nt":
        print(json.dumps({"status": "failed", "code": "LINUX_WORKER_REQUIRED"}))
        raise SystemExit(2)
    app = None
    identifier = None
    if args.command == "wait":
        try:
            identifier = str(UUID(args.probe_id))
        except ValueError, TypeError, AttributeError:
            parser.error("wait requires a UUID probe-id")
    try:
        if args.command == "broker-check":
            broker_check()
            print(json.dumps({"status": "reachable"}))
            return
        if args.command == "dispatch":
            run_dispatcher()
            return
        app = create_celery()
        if args.command == "worker":
            database_url()
            credentials(storage_settings())
            worker = app.Worker(
                pool="prefork",
                concurrency=1,
                queues=[QUEUE],
                hostname=f"finsight@{socket.gethostname()}",
                quiet=True,
                loglevel="INFO",
                without_gossip=True,
                without_mingle=True,
                without_heartbeat=True,
                max_tasks_per_child=100,
            )
            worker.start()
            if worker.exitcode:
                raise SystemExit(worker.exitcode)
            return
        broker_check()
        if args.command != "wait":
            identifier, _ = submit_probe(app)
        if args.command == "submit":
            print(json.dumps({"status": "submitted", "probe_id": identifier}))
            return
        result = await_probe(app, identifier, timeout=args.timeout)
        if args.command == "health" and result.worker != f"finsight@{socket.gethostname()}":
            raise RuntimeError("Another worker processed this node's probe")
        print(result.model_dump_json())
    except ConfigurationError:
        event("queue_failed", level=logging.ERROR, code="CONFIGURATION_INVALID")
        print(json.dumps({"status": "failed", "code": "CONFIGURATION_INVALID"}))
        raise SystemExit(2) from None
    except AuthenticationError:
        event("queue_failed", level=logging.ERROR, code="QUEUE_AUTH_FAILED")
        print(json.dumps({"status": "failed", "code": "QUEUE_AUTH_FAILED"}))
        raise SystemExit(2) from None
    except TimeoutError:
        print(json.dumps({"status": "failed", "code": "RESULT_TIMEOUT", "probe_id": identifier}))
        raise SystemExit(3) from None
    except Exception:
        event("queue_failed", level=logging.ERROR, code="QUEUE_UNAVAILABLE")
        print(json.dumps({"status": "failed", "code": "QUEUE_UNAVAILABLE"}))
        raise SystemExit(2) from None
    finally:
        if app is not None:
            app.close()


if __name__ == "__main__":
    main()
