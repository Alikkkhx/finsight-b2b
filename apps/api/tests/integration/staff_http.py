"""Staff lifecycle through the actual same-origin edge and private API."""

import os
from urllib.parse import urlsplit

import httpx2 as httpx
from auth_fixture import create_fixture, remove_fixture


def test_edge_staff_directory_and_guarded_mutations():
    data = create_fixture()
    origin = os.environ["FINSIGHT_HTTP_TEST_ORIGIN"]
    users = "/api/v1/users"
    branches = "/api/v1/branches"
    auth = "/api/v1/auth"
    try:
        with httpx.Client(
            base_url="http://auth-edge:3000",
            headers={"Host": urlsplit(origin).netloc},
            timeout=15,
            trust_env=False,
        ) as browser:
            assert browser.get(users).status_code == 401
            assert browser.get(branches).status_code == 401
            csrf = browser.get(auth + "/csrf")
            assert csrf.status_code == 200
            headers = {"Origin": origin, "X-CSRF-Token": csrf.json()["csrf_token"]}
            credentials = {key: data[key] for key in ("organization_slug", "email", "password")}
            assert (
                browser.post(auth + "/login", json=credentials, headers=headers).status_code == 200
            )
            branch_page = browser.get(branches, params={"limit": 1})
            assert branch_page.status_code == 200
            assert branch_page.headers["cache-control"] == "no-store"
            assert branch_page.json() == {
                "items": [
                    {
                        "id": data["branch_id"],
                        "branch_code": "17",
                        "name": "Synthetic auth acceptance branch",
                        "status": "active",
                    }
                ],
                "next_cursor": None,
            }
            assert browser.post(branches).status_code == 404
            csrf = browser.get(auth + "/csrf")
            assert csrf.status_code == 200
            headers["X-CSRF-Token"] = csrf.json()["csrf_token"]

            plan = {
                "roles": ["viewer"],
                "scope_mode": "assigned",
                "branch_ids": [],
                "permissions": [],
            }
            body = {
                "email": "edge-staff@example.com",
                "password": data["password"],
                "assignment": plan,
            }
            assert browser.post(users, json=body).status_code == 403
            response = browser.post(users, json=body, headers=headers)
            assert response.status_code == 201
            assert response.headers["cache-control"] == "no-store"
            member = response.json()
            assert member["assignment"] == plan
            assert set(member) == {"id", "email", "assignment", "status", "authorization_version"}
            assert member["status"] == "active" and member["authorization_version"] == "1"

            page = browser.get(users, params={"limit": 3})
            assert page.status_code == 200
            assert page.headers["cache-control"] == "no-store"
            assert {item["email"] for item in page.json()["items"]} == {
                data["email"],
                body["email"],
            }
            access_path = f"{users}/{member['id']}/access"
            assert browser.get(access_path).status_code == 404
            compact_path = access_path.replace(member["id"], member["id"].replace("-", ""))
            assert browser.put(compact_path).status_code == 404
            replacement = plan | {"roles": ["bank_analyst"]}
            update = browser.put(
                access_path,
                json={
                    "assignment": replacement,
                    "expected_authorization_version": member["authorization_version"],
                },
                headers=headers,
            )
            assert update.status_code == 200
            assert update.json() == member | {
                "assignment": replacement,
                "authorization_version": "2",
            }
            retired = browser.post(
                f"{users}/{member['id']}/deactivate",
                json={"expected_authorization_version": update.json()["authorization_version"]},
                headers=headers,
            )
            assert retired.status_code == 200
            assert retired.json()["status"] == "inactive"
            assert retired.json()["authorization_version"] == "3"
    finally:
        remove_fixture(data["organization_id"], data["organization_slug"])
