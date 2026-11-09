"""Local queue settings and file-backed credentials; no passwords in URLs/config."""

import re
from pathlib import Path

from pydantic import ValidationError
from redis import Redis
from redis.backoff import NoBackoff
from redis.credentials import CredentialProvider
from redis.retry import Retry

from app.core.config import ConfigurationError, QueueSettings

ROOT = Path(__file__).resolve().parents[4]


def queue_settings() -> QueueSettings:
    try:
        return QueueSettings()
    except ValidationError:
        raise ConfigurationError("Invalid queue configuration; check FINSIGHT_* settings") from None


class QueueCredentials(CredentialProvider):
    def __init__(self, settings: QueueSettings | None = None):
        self.settings = settings if settings is not None else queue_settings()

    def get_credentials(self) -> tuple[str, str]:
        path = self.settings.queue_secret_file
        if not path.is_absolute():
            path = ROOT / path
        try:
            password = path.read_text(encoding="utf-8").strip()
        except OSError:
            raise ConfigurationError("Queue credential file is missing or unreadable") from None
        if not re.fullmatch(r"[A-Za-z0-9_-]{43,128}", password):
            raise ConfigurationError("Queue credential file is invalid")
        return "finsight_queue", password


def broker_client() -> Redis:
    settings = queue_settings()
    return Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        credential_provider=QueueCredentials(settings),
        retry=Retry(NoBackoff(), 0),
        socket_connect_timeout=2,
        socket_timeout=2,
    )


def redis_url(settings: QueueSettings, database: int) -> str:
    host = "[::1]" if settings.redis_host == "::1" else settings.redis_host
    return (
        f"redis://{host}:{settings.redis_port}/{database}"
        "?credential_provider=app.workers.config.QueueCredentials"
    )
