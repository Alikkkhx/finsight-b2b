"""Environment-only settings; neither validation errors nor repr expose inputs."""

from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigurationError(ValueError):
    """Safe startup failure, suitable for the operator log."""


class RuntimeSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FINSIGHT_", frozen=True, hide_input_in_errors=True
    )

    environment: Literal["development", "test"] = "development"
    runtime_profile: Literal["host", "compose"] = "host"


class DatabaseSettings(RuntimeSettings):
    db_host: str = Field(default="127.0.0.1", min_length=1, max_length=253, repr=False)
    db_port: int = Field(default=55432, ge=1, le=65535)
    db_name: str = Field(default="finsight", min_length=1, max_length=63, repr=False)
    db_secret_dir: Path = Field(default=Path(".local/db"), repr=False)


class QueueSettings(RuntimeSettings):
    redis_host: Literal["127.0.0.1", "::1", "redis"] = "127.0.0.1"
    redis_port: int = Field(default=56379, ge=1, le=65535)
    queue_secret_file: Path = Field(default=Path(".local/queue/queue-password"), repr=False)


class StorageSettings(RuntimeSettings):
    s3_endpoint: Literal["http://seaweedfs:8333"] = "http://seaweedfs:8333"
    s3_bucket: Literal["finsight-private"] = "finsight-private"
    s3_secret_file: Path = Field(default=Path(".local/storage/credentials.json"), repr=False)
    s3_max_object_bytes: int = Field(default=25 * 1024 * 1024, ge=1, le=25 * 1024 * 1024)


class Settings(DatabaseSettings, QueueSettings, StorageSettings):
    csv_preview_max_rows: int = Field(default=100_000, ge=1, le=100_000)
    csv_preview_max_columns: int = Field(default=64, ge=1, le=64)
    session_key_file: Path = Field(default=Path(".local/auth/access-key"), repr=False)
    auth_public_origin: str = Field(default="https://localhost:3000", repr=False)
    auth_insecure_local: bool = False
    auth_edge_peer: Literal["auth-edge"] | None = None
    # Wildcard binding exists only inside the explicit private Compose profile.
    api_host: Literal["127.0.0.1", "::1", "0.0.0.0"] = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["INFO", "WARNING", "ERROR"] = "INFO"

    @model_validator(mode="after")
    def private_bind(self):
        if self.api_host == "0.0.0.0" and self.runtime_profile != "compose":
            raise ValueError("Wildcard API bind requires the private Compose profile")
        if self.auth_edge_peer is not None and self.runtime_profile != "compose":
            raise ValueError("Authentication edge requires the private Compose profile")
        from app.modules.auth.http.protocol import canonical_origin

        canonical_origin(self.auth_public_origin, insecure=self.auth_insecure_local)
        return self


def load_settings() -> Settings:
    try:
        return Settings()
    except ValidationError:
        raise ConfigurationError("Invalid API configuration; check FINSIGHT_* settings") from None
