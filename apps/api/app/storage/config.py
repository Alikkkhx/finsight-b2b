"""Explicit local S3 endpoint and file credentials; no AWS discovery fallback."""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import ConfigurationError

ROOT = Path(__file__).resolve().parents[4]


class StorageSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FINSIGHT_", frozen=True, hide_input_in_errors=True
    )
    environment: Literal["development", "test"] = "development"
    s3_endpoint: Literal["http://seaweedfs:8333"] = "http://seaweedfs:8333"
    s3_bucket: Literal["finsight-private"] = "finsight-private"
    s3_secret_file: Path = Field(default=Path(".local/storage/credentials.json"), repr=False)
    s3_max_object_bytes: int = Field(default=25 * 1024 * 1024, ge=1, le=25 * 1024 * 1024)


def storage_settings() -> StorageSettings:
    try:
        return StorageSettings()
    except ValidationError:
        raise ConfigurationError(
            "Invalid storage configuration; check FINSIGHT_* settings"
        ) from None


@dataclass(frozen=True)
class StorageCredentials:
    access_key: str = field(repr=False)
    secret_key: str = field(repr=False)


def credentials(settings: StorageSettings) -> StorageCredentials:
    path = settings.s3_secret_file
    if not path.is_absolute():
        path = ROOT / path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or set(data) != {"access_key", "secret_key"}:
            raise ValueError
        for value in data.values():
            if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", value):
                raise ValueError
    except OSError, ValueError, UnicodeError:
        raise ConfigurationError("Storage credential file is missing or invalid") from None
    return StorageCredentials(**data)
