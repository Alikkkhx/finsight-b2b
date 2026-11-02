"""Environment-only settings; neither validation errors nor repr expose inputs."""

from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigurationError(ValueError):
    """Safe startup failure, suitable for the operator log."""


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FINSIGHT_", frozen=True, hide_input_in_errors=True
    )

    db_host: str = Field(default="127.0.0.1", min_length=1, max_length=253, repr=False)
    db_port: int = Field(default=55432, ge=1, le=65535)
    db_name: str = Field(default="finsight", min_length=1, max_length=63, repr=False)
    db_secret_dir: Path = Field(default=Path(".local/db"), repr=False)


class Settings(DatabaseSettings):
    # Only the synthetic local/test profile exists at this step.
    environment: Literal["development", "test"] = "development"
    api_host: Literal["127.0.0.1", "::1"] = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["INFO", "WARNING", "ERROR"] = "INFO"


def load_settings() -> Settings:
    try:
        return Settings()
    except ValidationError:
        raise ConfigurationError("Invalid API configuration; check FINSIGHT_* settings") from None
