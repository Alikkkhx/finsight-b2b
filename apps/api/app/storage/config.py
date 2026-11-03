"""Explicit local S3 endpoint and file credentials; no AWS discovery fallback."""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from app.core.config import ConfigurationError, StorageSettings

ROOT = Path(__file__).resolve().parents[4]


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
