"""Local queue settings and file-backed credentials; no passwords in URLs/config."""

import re
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from redis.credentials import CredentialProvider

from app.core.config import ConfigurationError

ROOT = Path(__file__).resolve().parents[4]


class QueueSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FINSIGHT_", frozen=True, hide_input_in_errors=True
    )
    environment: Literal["development", "test"] = "development"
    redis_host: Literal["127.0.0.1", "::1", "redis"] = "127.0.0.1"
    redis_port: int = Field(default=56379, ge=1, le=65535)
    queue_secret_file: Path = Field(default=Path(".local/queue/queue-password"), repr=False)


def queue_settings() -> QueueSettings:
    try:
        return QueueSettings()
    except ValidationError:
        raise ConfigurationError("Invalid queue configuration; check FINSIGHT_* settings") from None


class QueueCredentials(CredentialProvider):
    def get_credentials(self) -> tuple[str, str]:
        path = queue_settings().queue_secret_file
        if not path.is_absolute():
            path = ROOT / path
        try:
            password = path.read_text(encoding="utf-8").strip()
        except OSError:
            raise ConfigurationError("Queue credential file is missing or unreadable") from None
        if not re.fullmatch(r"[A-Za-z0-9_-]{43,128}", password):
            raise ConfigurationError("Queue credential file is invalid")
        return "finsight_queue", password


def redis_url(settings: QueueSettings, database: int) -> str:
    host = "[::1]" if settings.redis_host == "::1" else settings.redis_host
    return (
        f"redis://{host}:{settings.redis_port}/{database}"
        "?credential_provider=app.workers.config.QueueCredentials"
    )
