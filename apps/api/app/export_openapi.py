"""Canonical schema export without environment, credentials, lifespan or database I/O."""

import json
import sys

from pydantic_settings import PydanticBaseSettingsSource

from app.core.config import Settings
from app.main import create_app


class ExportSettings(Settings):
    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[Settings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # Still validate all defaults; only operator/environment sources are excluded.
        return (init_settings,)


def export_schema() -> str:
    app = create_app(ExportSettings(environment="test"))
    return json.dumps(app.openapi(), ensure_ascii=False, sort_keys=True, indent=2) + "\n"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    sys.stdout.write(export_schema())
