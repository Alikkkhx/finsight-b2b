"""Actual ASGI-server transport on the private API, with cleaned synthetic credentials."""

import os
import socket
from urllib.parse import urlsplit

import httpx2 as httpx
from app.db.connection import database_engine
from app.modules.auth.http.limiter import AuthLimiter
from app.modules.auth.sessions.config import load_codec
from auth_fixture import create_fixture, remove_fixture
from sqlalchemy import text


def test_live_cookie_auth_lifecycle_and_rejections():
    data = create_fixture()
    origin = os.environ["FINSIGHT_HTTP_TEST_ORIGIN"]
    try:
        with httpx.Client(base_url="http://api:8000", timeout=15, trust_env=False) as client:
            path = "/api/v1/auth/"
            assert client.get(path + "me").status_code == 401
            csrf = client.get(path + "csrf")
            assert csrf.status_code == 200
            headers = {"Origin": origin, "X-CSRF-Token": csrf.json()["csrf_token"]}
            body = {key: data[key] for key in ("organization_slug", "email", "password")}
            assert client.post(path + "login", json=body).status_code == 403
            response = client.post(path + "login", json=body, headers=headers)
            assert response.status_code == 200
            assert response.json() == {"status": "authenticated"}
            assert client.get(path + "me").json()["organization_id"] == data["organization_id"]
            token = client.get(path + "csrf").json()["csrf_token"]
            headers["X-CSRF-Token"] = token
            assert client.post(path + "refresh", headers=headers).status_code == 200
            token = client.get(path + "csrf").json()["csrf_token"]
            headers["X-CSRF-Token"] = token
            assert client.post(path + "logout", headers=headers).status_code == 200
            assert not list(client.cookies)
            assert client.get(path + "me").status_code == 401
    finally:
        remove_fixture(data["organization_id"], data["organization_slug"])


def test_edge_routes_only_auth_and_budgets_the_real_peer():
    origin = os.environ["FINSIGHT_HTTP_TEST_ORIGIN"]
    host = urlsplit(origin).netloc
    with socket.create_connection(("auth-edge", 3000), timeout=3) as connection:
        peer = connection.getsockname()[0]
    engine = database_engine("migrator")
    limiter = AuthLimiter(engine, load_codec())
    digest = limiter.digest("csrf_ip", peer)

    def attempts():
        with engine.connect() as connection:
            return (
                connection.scalar(
                    text(
                        "SELECT attempts FROM app.auth_rate_limits "
                        "WHERE kind='csrf_ip' AND key_digest=:digest "
                        "AND expires_at>clock_timestamp()"
                    ),
                    {"digest": digest},
                )
                or 0
            )

    try:
        with (
            httpx.Client(base_url="http://auth-edge:3000", timeout=10, trust_env=False) as edge,
            httpx.Client(base_url="http://api:8000", timeout=10, trust_env=False) as direct,
        ):
            assert edge.get("/login", headers={"Host": "wrong.example"}).status_code == 403
            assert edge.get("/api/v1/openapi.json", headers={"Host": host}).status_code == 404
            path = "/api/v1/auth/csrf"
            forged = {"X-FinSight-Client-IP": "203.0.113.12"}
            assert direct.get(path, headers=forged).status_code == 400
            before = attempts()
            for value in ("203.0.113.12", "203.0.113.14"):
                response = edge.get(
                    path,
                    headers={
                        "Host": host,
                        "X-FinSight-Client-IP": value,
                        "X-Forwarded-For": value,
                        "Forwarded": f"for={value}",
                    },
                )
                assert response.status_code == 200
                assert response.headers["cache-control"] == "no-store"
            assert attempts() == before + 2
    finally:
        engine.dispose()
