"""Real PostgreSQL is required; unavailable dependencies must fail, not skip."""

import json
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


@pytest.fixture
def probe_credentials(tmp_path):
    key = tmp_path / "session-key"
    key.write_text("ab" * 32, encoding="ascii")
    queue = tmp_path / "queue-password"
    queue.write_text("q" * 43, encoding="utf-8")
    storage = tmp_path / "storage.json"
    storage.write_text(
        json.dumps({"access_key": "a" * 32, "secret_key": "s" * 43}), encoding="utf-8"
    )
    return {"queue_secret_file": queue, "s3_secret_file": storage, "session_key_file": key}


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


@pytest.fixture
def bootstrapped(engines):
    """Remove only successful bootstrap fixtures, never unrelated tenant data."""
    from app.db.tenant import tenant_transaction

    created = []
    try:
        yield created
    finally:
        for result in created:
            with tenant_transaction(engines["migrator"], result.organization_id) as c:
                for table in (
                    "refresh_tokens",
                    "auth_sessions",
                    "user_permissions",
                    "user_branch_grants",
                    "user_scope",
                    "user_roles",
                    "roles",
                    "audit_logs",
                    "users",
                    "branches",
                ):
                    c.execute(
                        text(f"DELETE FROM app.{table} WHERE organization_id=:org"),
                        {"org": result.organization_id},
                    )
                c.execute(
                    text("DELETE FROM app.organizations WHERE id=:org"),
                    {"org": result.organization_id},
                )


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    # Driver tracebacks can contain connection arguments even without --showlocals.
    outcome = yield
    report = outcome.get_result()
    directory = Path(os.environ.get("FINSIGHT_DB_SECRET_DIR", API.parents[1] / ".local/db"))
    if report.failed and report.longrepr:
        safe = str(report.longrepr)
        key_file = Path(
            os.environ.get("FINSIGHT_SESSION_KEY_FILE", API.parents[1] / ".local/auth/access-key")
        )
        if key_file.is_file():
            try:
                secret = key_file.read_text(encoding="ascii").strip()
                if secret:
                    safe = safe.replace(secret, "[REDACTED]")
                    raw_key = bytes.fromhex(secret)
                    safe = safe.replace(repr(raw_key), "[REDACTED]")
            except OSError, ValueError:
                pass
        storage_file = Path(
            os.environ.get(
                "FINSIGHT_S3_SECRET_FILE", API.parents[1] / ".local/storage/credentials.json"
            )
        )
        if storage_file.is_file():
            try:
                values = json.loads(storage_file.read_text(encoding="utf-8"))
                for name in ("access_key", "secret_key"):
                    secret = values.get(name) if isinstance(values, dict) else None
                    if isinstance(secret, str) and secret:
                        safe = safe.replace(secret, "[REDACTED]")
            except OSError, ValueError:
                pass  # Invalid file is handled by configuration tests, not disclosed here.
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
