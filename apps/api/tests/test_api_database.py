"""Readiness on the real PostgreSQL instance, not a mocked connection."""

from app.core.config import Settings
from app.health import postgresql_ready
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import text


def test_postgresql_probe_uses_runtime_role_and_preserves_schema(engines, probe_credentials):
    query = text("SELECT tablename FROM pg_tables WHERE schemaname='app' ORDER BY tablename")
    with engines["migrator"].connect() as connection:
        before = connection.scalars(query).all()
    app = create_app(Settings(environment="test", **probe_credentials))
    with TestClient(app) as client:
        assert client.get("/health/live").status_code == 200
        assert postgresql_ready(app.state.health_engine) is True
        with app.state.health_engine.connect() as connection:
            assert connection.scalar(text("SELECT current_user")) == "finsight_runtime"
            assert connection.scalar(text("SHOW statement_timeout")) == "1s"
        old_pool = app.state.health_engine.pool
        assert old_pool.checkedin() > 0
    assert old_pool.checkedin() == 0
    assert app.state.health_engine.pool is not old_pool
    with engines["migrator"].connect() as connection:
        assert (
            connection.scalars(query).all()
            == before
            == [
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
        )
