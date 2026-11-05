"""Actual ASGI-server transport on the private API, with cleaned synthetic credentials."""

import os

import httpx2 as httpx
from auth_fixture import create_fixture, remove_fixture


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
