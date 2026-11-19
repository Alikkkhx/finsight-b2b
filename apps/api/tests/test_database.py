"""Privilege boundaries and the current Alembic graph, exercised on PostgreSQL."""

from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from app.db.connection import database_url
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

API = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("role", ["runtime", "migrator"])
def test_login_roles_have_no_cluster_privileges(engines, role):
    with engines[role].connect() as connection:
        actual = connection.execute(
            text("""SELECT current_user, rolsuper, rolcreatedb, rolcreaterole,
                           rolreplication, rolbypassrls, rolinherit
                    FROM pg_roles WHERE rolname=current_user""")
        ).one()
        assert actual == (f"finsight_{role}", False, False, False, False, False, False)
        assert connection.scalar(text("SHOW timezone")) == "UTC"


def test_migration_head_and_no_schema_drift(engines):
    config = Config(str(API / "alembic.ini"))
    command.upgrade(config, "head")
    command.current(config, check_heads=True)
    command.check(config)
    with engines["migrator"].connect() as connection:
        assert connection.scalars(
            text("SELECT version_num FROM migration.alembic_version")
        ).all() == ["0019"]
        tables = connection.scalars(
            text("SELECT tablename FROM pg_tables WHERE schemaname='app'")
        ).all()
        assert sorted(tables) == [
            "audit_logs",
            "auth_rate_limits",
            "auth_routes",
            "auth_sessions",
            "branch_release_heads",
            "branches",
            "coverage_controls",
            "data_releases",
            "dataset_mappings",
            "dataset_uploads",
            "dataset_versions",
            "datasets",
            "import_runs",
            "job_attempts",
            "job_routes",
            "jobs",
            "organizations",
            "outbox_events",
            "quality_reports",
            "refresh_tokens",
            "release_publications",
            "release_validations",
            "roles",
            "staged_disbursements",
            "user_branch_grants",
            "user_permissions",
            "user_roles",
            "user_scope",
            "users",
        ]


def test_runtime_dml_and_decimal_roundtrip(engines, probe_table):
    with engines["runtime"].begin() as connection:
        record_id = connection.scalar(
            text(f"INSERT INTO {probe_table} (amount) VALUES (:value) RETURNING id"),
            {"value": Decimal("1234567890123456.78")},
        )
        value = connection.scalar(
            text(f"SELECT amount FROM {probe_table} WHERE id=:id"), {"id": record_id}
        )
        assert value == Decimal("1234567890123456.78")
        assert isinstance(value, Decimal)
        connection.execute(
            text(f"UPDATE {probe_table} SET amount=:value WHERE id=:id"),
            {"value": Decimal("0.01"), "id": record_id},
        )
        assert connection.scalar(text(f"SELECT amount FROM {probe_table}")) == Decimal("0.01")
        connection.execute(text(f"DELETE FROM {probe_table} WHERE id=:id"), {"id": record_id})
        assert connection.scalar(text(f"SELECT count(*) FROM {probe_table}")) == 0


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE TABLE app.denied (id int)",
        "CREATE TABLE public.denied (id int)",
        "CREATE TEMP TABLE denied (id int)",
        "CREATE SCHEMA denied",
        "SET ROLE finsight_migrator",
        "SELECT * FROM migration.alembic_version",
        "SELECT * FROM app.job_routes",
        "SELECT * FROM app.staged_disbursements",
        "SELECT amount FROM app.staged_disbursements",
        "SELECT event_key FROM app.staged_disbursements",
        "INSERT INTO app.coverage_controls (id) VALUES (gen_random_uuid())",
        "UPDATE app.coverage_controls SET profile = 'disbursement-release-v1' WHERE false",
        "DELETE FROM app.coverage_controls WHERE false",
        "UPDATE app.release_validations SET error_count=0 WHERE false",
        "DELETE FROM app.release_validations WHERE false",
        "UPDATE app.data_releases SET state = 'draft' WHERE false",
        "DELETE FROM app.data_releases WHERE false",
        "UPDATE app.release_publications SET manifest_hash = manifest_hash WHERE false",
        "DELETE FROM app.release_publications WHERE false",
        "DELETE FROM app.branch_release_heads WHERE false",
        "UPDATE app.import_runs SET row_count = 0 WHERE false",
        "DELETE FROM app.staged_disbursements WHERE false",
        "UPDATE app.quality_reports SET error_count = 0 WHERE false",
        "DELETE FROM app.quality_reports WHERE false",
        "UPDATE app.job_routes SET wake_at = NULL WHERE false",
        "UPDATE app.jobs SET parsed_rows = 0 WHERE false",
        "UPDATE app.job_attempts SET state = 'running' WHERE false",
        "UPDATE app.outbox_events SET published_at = NULL WHERE false",
        "SELECT app.settle_parse_job(NULL, NULL, true, NULL, NULL, NULL)",
    ],
)
def test_runtime_cannot_create_or_escalate(engines, statement):
    with engines["runtime"].connect() as connection:
        with pytest.raises(DBAPIError) as error:
            connection.execute(text(statement))
        assert error.value.orig.sqlstate == "42501"


@pytest.mark.parametrize(
    "statement", ["ALTER TABLE {} ADD COLUMN denied int", "DROP TABLE {}", "TRUNCATE {}"]
)
def test_runtime_does_not_own_tables(engines, probe_table, statement):
    with engines["runtime"].connect() as connection:
        with pytest.raises(DBAPIError) as error:
            connection.execute(text(statement.format(probe_table)))
        assert error.value.orig.sqlstate == "42501"


def test_invalid_password_rejected(engines):
    from sqlalchemy import create_engine

    engine = create_engine(
        database_url().set(password="invalid-test-password"), connect_args={"connect_timeout": 3}
    )
    try:
        with pytest.raises(DBAPIError):
            with engine.connect():
                pytest.fail("Invalid password was accepted")
    finally:
        engine.dispose()


def test_missing_credentials_fail_closed(monkeypatch, tmp_path):
    monkeypatch.setenv("FINSIGHT_DB_SECRET_DIR", str(tmp_path))
    with pytest.raises(ValueError, match="credential file"):
        database_url()


def test_connection_url_redacts_password():
    url = database_url()
    assert url.password not in str(url)
