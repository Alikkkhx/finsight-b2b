"""Readiness on the real PostgreSQL instance, not a mocked connection."""

from app.core.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import text


def test_readiness_uses_runtime_role_and_preserves_empty_schema(engines):
    app = create_app(Settings(environment="test"))
    with TestClient(app) as client:
        response = client.get("/health/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ready", "checks": {"postgresql": "up"}}
        with app.state.health_engine.connect() as connection:
            assert connection.scalar(text("SELECT current_user")) == "finsight_runtime"
            assert connection.scalar(text("SHOW statement_timeout")) == "1s"
        old_pool = app.state.health_engine.pool
        assert old_pool.checkedin() > 0
    assert old_pool.checkedin() == 0
    assert app.state.health_engine.pool is not old_pool
    with engines["migrator"].connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM pg_tables WHERE schemaname='app'")) == 0
