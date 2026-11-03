"""Separate one-shot migration entry point, never using runtime or bootstrap credentials."""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.core.logging import configure_logging, event


def main():
    configure_logging("INFO")
    try:
        command.upgrade(Config(str(Path(__file__).resolve().parents[2] / "alembic.ini")), "head")
    except Exception:
        event("migration_failed", level=logging.ERROR, code="MIGRATION_FAILED")
        raise SystemExit(2) from None
    event("migration_completed")


if __name__ == "__main__":
    main()
