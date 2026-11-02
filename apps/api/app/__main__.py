"""Supported local entry point with safe logs and loopback binding."""

import logging

import uvicorn

from app.core.config import ConfigurationError, load_settings
from app.core.logging import configure_logging, event
from app.main import create_app


def main() -> None:
    configure_logging("INFO")
    try:
        settings = load_settings()
        app = create_app(settings)
    except ConfigurationError:
        event("configuration_invalid", level=logging.ERROR, code="INVALID_CONFIGURATION")
        raise SystemExit(2) from None
    configure_logging(settings.log_level)
    uvicorn.run(
        app,
        host=settings.api_host,
        port=settings.api_port,
        access_log=False,
        proxy_headers=False,
        server_header=False,
        log_config=None,
        limit_concurrency=64,
        timeout_keep_alive=5,
    )


if __name__ == "__main__":
    main()
