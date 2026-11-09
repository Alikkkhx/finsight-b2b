"""Allowlisted JSON events: no arbitrary messages, arguments or exception dumps."""

import json
import logging
import math
from datetime import UTC, datetime
from logging.config import dictConfig

EVENTS = {
    "authentication_denied",
    "authentication_throttled",
    "http_request",
    "request_failed",
    "dependency_unavailable",
    "api_started",
    "api_stopped",
    "configuration_invalid",
    "worker_started",
    "worker_stopped",
    "probe_completed",
    "job_dispatcher_started",
    "job_dispatcher_stopped",
    "queue_failed",
    "storage_checked",
    "storage_failed",
    "migration_completed",
    "migration_failed",
}
LOGGER = logging.getLogger("finsight.api")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        event = getattr(record, "event", None)
        known_event = isinstance(event, str) and event in EVENTS
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "event": event if known_event else "server_event",
        }
        if record.name == "finsight.api" and known_event:
            for key in ("request_id", "method", "route", "status_code", "duration_ms", "code"):
                value = record.__dict__.get(key)
                if (
                    isinstance(value, (str, int))
                    or isinstance(value, float)
                    and math.isfinite(value)
                ):
                    payload[key] = value
        return json.dumps(payload, ensure_ascii=False, allow_nan=False)


def event(name: str, *, level: int = logging.INFO, **fields: str | int | float) -> None:
    if name not in EVENTS:
        raise ValueError("Unknown operational event")
    LOGGER.log(level, name, extra={"event": name, **fields})


def configure_logging(level: str) -> None:
    dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {"json": {"()": JsonFormatter}},
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "formatter": "json",
                    "stream": "ext://sys.stderr",
                }
            },
            "root": {"handlers": ["console"], "level": level},
            "loggers": {
                "finsight.api": {"handlers": [], "level": level, "propagate": True},
                "uvicorn": {"handlers": [], "level": level, "propagate": True},
                "uvicorn.error": {"handlers": [], "level": level, "propagate": True},
                "uvicorn.access": {"handlers": [], "level": "CRITICAL", "propagate": False},
            },
        }
    )
