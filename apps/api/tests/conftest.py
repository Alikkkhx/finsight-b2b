"""Real PostgreSQL is required; unavailable dependencies must fail, not skip."""

import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from app.db.connection import database_engine
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

API = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def engines():
    values = {role: database_engine(role) for role in ("runtime", "migrator")}
    try:
        for engine in values.values():
            try:
                with engine.connect() as connection:
                    assert connection.scalar(text("SELECT 1")) == 1
            except DBAPIError:
                pytest.fail(
                    "PostgreSQL is unavailable; check the dev service and credentials",
                    pytrace=False,
                )
        command.upgrade(Config(str(API / "alembic.ini")), "head")
        yield values
    finally:
        for engine in values.values():
            engine.dispose()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    # Driver tracebacks can contain connection arguments even without --showlocals.
    outcome = yield
    report = outcome.get_result()
    directory = Path(os.environ.get("FINSIGHT_DB_SECRET_DIR", API.parents[1] / ".local/db"))
    if report.failed and report.longrepr:
        safe = str(report.longrepr)
        queue_file = Path(
            os.environ.get(
                "FINSIGHT_QUEUE_SECRET_FILE", API.parents[1] / ".local/queue/queue-password"
            )
        )
        if queue_file.is_file():
            secret = queue_file.read_text(encoding="utf-8").strip()
            if secret:
                safe = safe.replace(secret, "[REDACTED]")
        if directory.is_dir():
            for file in directory.glob("*-password"):
                secret = file.read_text(encoding="utf-8").strip()
                if secret:
                    safe = safe.replace(secret, "[REDACTED]")
        report.longrepr = safe


@pytest.fixture
def probe_table(engines):
    # Technical, random-named fixture only; no business schema migration or data.
    name = "app.probe_" + uuid4().hex
    with engines["migrator"].begin() as connection:
        connection.execute(
            text(f"CREATE TABLE {name} (id bigserial PRIMARY KEY, amount numeric(20,2))")
        )
    try:
        yield name
    finally:
        with engines["migrator"].begin() as connection:
            connection.execute(text(f"DROP TABLE {name}"))
