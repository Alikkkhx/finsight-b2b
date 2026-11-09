"""Staff routes through the ASGI application with real credentials and PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from ipaddress import IPv6Address
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from app.core.config import Settings
from app.db.tenant import tenant_transaction
from app.main import create_app
from app.modules.auth.access.repository import lock_access_read
from app.modules.auth.bootstrap.schemas import BootstrapSpec
from app.modules.auth.bootstrap.service import bootstrap_organization
from app.modules.auth.http.cookies import cookie_names
from app.modules.auth.http.limiter import KINDS
from app.modules.auth.http.protocol import client_address
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text

ORIGIN = "https://bank.example"
USERS = "/api/v1/users"
BRANCHES = "/api/v1/branches"
AUTH = "/api/v1/auth"
ADMIN = "admin@example.com"
ADMIN_PASSWORD = "Synthetic staff administrator password"
STAFF_PASSWORD = "Synthetic newly created staff password"


@dataclass(frozen=True)
class Bank:
    id: UUID
    slug: str
    admin: UUID
    branches: tuple[UUID, UUID]


@pytest.fixture
def bank_factory(engines, bootstrapped):
    def create_bank():
        slug = "staff-test-" + uuid4().hex
        result = bootstrap_organization(
            engines["migrator"],
            BootstrapSpec(
                organization_slug=slug,
                organization_name="Synthetic staff acceptance bank",
                admin_email=ADMIN,
            ),
            SecretStr(ADMIN_PASSWORD),
        )
        bootstrapped.append(result)
        branches = (uuid4(), uuid4())
        with tenant_transaction(engines["migrator"], result.organization_id) as connection:
            connection.execute(
                text(
                    "INSERT INTO app.branches(id,organization_id,branch_code,name) "
                    "VALUES(:id,:org,:code,'Synthetic staff acceptance branch')"
                ),
                [
                    {"id": branch, "org": result.organization_id, "code": str(index)}
                    for index, branch in enumerate(branches, start=1)
                ],
            )
        return Bank(result.organization_id, slug, result.admin_user_id, branches)

    return create_bank


def csrf(client):
    response = client.get(AUTH + "/csrf")
    assert response.status_code == 200
    return response.json()["csrf_token"]


def mutation_headers(client):
    return {"Origin": ORIGIN, "X-CSRF-Token": csrf(client)}


@pytest.fixture
def staff_http(engines, probe_credentials):
    settings = Settings(environment="test", auth_public_origin=ORIGIN, **probe_credentials)
    app = create_app(settings)
    # Independent test peer in the IPv6 documentation network.
    peer = str(IPv6Address(int(IPv6Address("2001:db8::")) | (uuid4().int & ((1 << 96) - 1))))
    accounts = set()
    with ExitStack() as clients:
        browser = clients.enter_context(TestClient(app, base_url=ORIGIN, client=(peer, 50000)))
        limiter = app.state.auth_resources.limiter

        def new_browser():
            # The primary client already owns the application's lifespan.
            client = TestClient(app, base_url=ORIGIN, client=(peer, 50000))
            clients.callback(client.close)
            return client

        def login(client, bank, email=ADMIN, password=ADMIN_PASSWORD):
            accounts.add(bank.slug + "\0" + email.strip().lower())
            return client.post(
                AUTH + "/login",
                json={"organization_slug": bank.slug, "email": email, "password": password},
                headers=mutation_headers(client),
            )

        try:
            yield browser, new_browser, login, settings
        finally:
            scope = client_address(peer)
            keys = [limiter.digest(kind, scope) for kind in KINDS if kind.endswith("_ip")]
            keys.extend(limiter.digest("login_account", account) for account in accounts)
            with engines["migrator"].begin() as connection:
                connection.execute(
                    text("DELETE FROM app.auth_rate_limits WHERE key_digest=ANY(:keys)"),
                    {"keys": keys},
                )


@pytest.mark.parametrize("path", [USERS, BRANCHES])
def test_directory_requires_session(staff_http, path):
    browser, _, _, _ = staff_http
    response = browser.get(path)
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHENTICATED"


def assignment(role, *, branches=(), permissions=()):
    return {
        "roles": [role],
        "scope_mode": "assigned",
        "branch_ids": [str(branch) for branch in branches],
        "permissions": list(permissions),
    }


def create_body(email, plan):
    return {"email": email, "password": STAFF_PASSWORD, "assignment": plan}


def create_member(browser, email="staff@example.com", plan=None):
    response = browser.post(
        USERS,
        json=create_body(email, plan if plan is not None else assignment("viewer")),
        headers=mutation_headers(browser),
    )
    assert response.status_code == 201
    return response.json()


def replace_access(browser, member_id, plan, version: int | str):
    return browser.put(
        f"{USERS}/{member_id}/access",
        json={"assignment": plan, "expected_authorization_version": str(version)},
        headers=mutation_headers(browser),
    )


def deactivate(browser, member_id, version: int | str):
    return browser.post(
        f"{USERS}/{member_id}/deactivate",
        json={"expected_authorization_version": str(version)},
        headers=mutation_headers(browser),
    )


def directory(browser):
    response = browser.get(USERS)
    assert response.status_code == 200
    return response.json()["items"]


def journal(engines, bank):
    with tenant_transaction(engines["migrator"], bank.id) as connection:
        return connection.execute(
            text(
                "SELECT actor_id,action,outcome,resource_id,metadata FROM app.audit_logs "
                "ORDER BY occurred_at,id"
            )
        ).all()


def test_directory_pages_are_disjoint_and_tenant_scoped(staff_http, bank_factory):
    browser, new_browser, login, _ = staff_http
    first, second = bank_factory(), bank_factory()
    assert login(browser, first).status_code == 200
    local_ids = {
        str(first.admin),
        create_member(browser)["id"],
        create_member(browser, "other@example.com")["id"],
    }
    foreign_browser = new_browser()
    assert login(foreign_browser, second).status_code == 200
    foreign_id = create_member(foreign_browser)["id"]

    params = {"limit": 1}
    seen = []
    for has_more in (True, True, False):
        response = browser.get(USERS, params=params)
        assert response.status_code == 200
        page = response.json()
        assert len(page["items"]) == 1
        seen.append(page["items"][0]["id"])
        if has_more:
            assert page["next_cursor"] == seen[-1]
            params["after"] = page["next_cursor"]
        else:
            assert page["next_cursor"] is None
    assert len(set(seen)) == len(seen)
    assert set(seen) == local_ids
    assert {item["id"] for item in directory(foreign_browser)} == {str(second.admin), foreign_id}


def test_branch_directory_pages_include_inactive_and_only_own_tenant(
    engines, staff_http, bank_factory
):
    browser, new_browser, login, _ = staff_http
    own, foreign = bank_factory(), bank_factory()
    with tenant_transaction(engines["migrator"], own.id) as connection:
        connection.execute(
            text("UPDATE app.branches SET status='inactive' WHERE id=:id AND organization_id=:org"),
            {"id": own.branches[1], "org": own.id},
        )
    assert login(browser, own).status_code == 200
    first = browser.get(BRANCHES, params={"limit": 1})
    assert first.status_code == 200
    assert first.headers["cache-control"] == "no-store"
    first_page = first.json()
    assert len(first_page["items"]) == 1
    assert first_page["next_cursor"] == first_page["items"][0]["id"]
    second = browser.get(BRANCHES, params={"limit": 1, "after": first_page["next_cursor"]})
    assert second.status_code == 200
    second_page = second.json()
    assert len(second_page["items"]) == 1
    assert second_page["next_cursor"] is None
    expected = [
        {
            "id": str(branch_id),
            "branch_code": code,
            "name": "Synthetic staff acceptance branch",
            "status": status,
        }
        for branch_id, code, status in zip(
            own.branches, ("1", "2"), ("active", "inactive"), strict=True
        )
    ]
    assert first_page["items"] + second_page["items"] == sorted(expected, key=lambda row: row["id"])

    foreign_browser = new_browser()
    assert login(foreign_browser, foreign).status_code == 200
    response = foreign_browser.get(BRANCHES)
    assert response.status_code == 200
    assert {row["id"] for row in response.json()["items"]} == {str(id) for id in foreign.branches}


def test_created_staff_can_sign_in_with_only_the_assigned_scope(engines, staff_http, bank_factory):
    browser, new_browser, login, _ = staff_http
    bank = bank_factory()
    assert login(browser, bank).status_code == 200
    plan = assignment(
        "bank_analyst", branches=bank.branches[:1], permissions=("customer_evidence:read",)
    )
    created = create_member(browser, "STAFF@example.com", plan)
    assert created == {
        "id": created["id"],
        "email": "staff@example.com",
        "status": "active",
        "authorization_version": "1",
        "assignment": plan,
    }
    with tenant_transaction(engines["migrator"], bank.id) as connection:
        password_hash = connection.scalar(
            text("SELECT password_hash FROM app.users WHERE id=:id"),
            {"id": UUID(created["id"])},
        )
    assert password_hash.startswith("$argon2id$")
    duplicate = browser.post(
        USERS,
        json=create_body("staff@example.com", plan),
        headers=mutation_headers(browser),
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "CONFLICT"
    assert {item["id"] for item in directory(browser)} == {str(bank.admin), created["id"]}

    member_browser = new_browser()
    assert login(member_browser, bank, created["email"], STAFF_PASSWORD).status_code == 200
    identity = member_browser.get(AUTH + "/me")
    assert identity.status_code == 200
    staff_identity = identity.json()
    assert staff_identity["organization_id"] == str(bank.id)
    assert staff_identity["user_id"] == created["id"]
    assert staff_identity["authorization_version"] == 1
    assert staff_identity["roles"] == ["bank_analyst"]
    assert staff_identity["branch_ids"] == [str(bank.branches[0])]
    assert "customer_evidence:read" in staff_identity["permissions"]
    assert "users:manage" not in staff_identity["permissions"]
    creation = [
        event
        for event in journal(engines, bank)
        if event.action == "user.create" and event.resource_id == UUID(created["id"])
    ]
    assert len(creation) == 1
    assert creation[0].actor_id == bank.admin
    assert creation[0].outcome == "succeeded"
    assert STAFF_PASSWORD not in str(creation[0].metadata)


def test_viewer_cannot_list_or_mutate_staff(engines, staff_http, bank_factory):
    admin, new_browser, login, _ = staff_http
    bank = bank_factory()
    assert login(admin, bank).status_code == 200
    member = create_member(admin, plan=assignment("viewer", branches=bank.branches[:1]))
    viewer = new_browser()
    assert login(viewer, bank, member["email"], STAFF_PASSWORD).status_code == 200
    before = directory(admin)
    responses = (
        viewer.get(USERS),
        viewer.get(BRANCHES),
        viewer.post(
            USERS,
            json=create_body("unwanted@example.com", assignment("organization_admin")),
            headers=mutation_headers(viewer),
        ),
        replace_access(viewer, member["id"], assignment("organization_admin"), 1),
        deactivate(viewer, str(bank.admin), 1),
    )
    assert all(response.status_code == 403 for response in responses)
    assert all(response.json()["code"] == "FORBIDDEN" for response in responses)
    assert directory(admin) == before
    denied = [
        event
        for event in journal(engines, bank)
        if event.actor_id == UUID(member["id"]) and event.action == "access.check"
    ]
    assert len(denied) == 5
    assert all(event.outcome == "denied" for event in denied)


def test_mutations_require_origin_and_csrf_bound_to_access_session(staff_http, bank_factory):
    browser, new_browser, login, settings = staff_http
    bank = bank_factory()
    preauth = csrf(browser)
    assert login(browser, bank).status_code == 200
    second_session = new_browser()
    assert login(second_session, bank).status_code == 200
    member = create_member(browser)
    before = directory(browser)
    token = csrf(browser)
    payload = create_body("csrf-attempt@example.com", assignment("viewer"))
    for headers in (
        {"Origin": ORIGIN},
        {"X-CSRF-Token": token},
        {"Origin": "https://other.example", "X-CSRF-Token": token},
        {"Origin": ORIGIN, "X-CSRF-Token": "forged"},
    ):
        assert browser.post(USERS, json=payload, headers=headers).status_code == 403

    # Matching header and cookie are insufficient when signed for another session.
    name = cookie_names(settings).csrf
    for alien_token in (preauth, csrf(second_session)):
        browser.cookies.set(name, alien_token, domain="bank.example", path="/")
        response = browser.post(
            USERS, json=payload, headers={"Origin": ORIGIN, "X-CSRF-Token": alien_token}
        )
        assert response.status_code == 403

    assert (
        browser.put(
            f"{USERS}/{member['id']}/access",
            json={"assignment": assignment("bank_analyst"), "expected_authorization_version": "1"},
            headers={"Origin": ORIGIN},
        ).status_code
        == 403
    )
    assert (
        browser.post(
            f"{USERS}/{member['id']}/deactivate",
            json={"expected_authorization_version": "1"},
            headers={"Origin": ORIGIN},
        ).status_code
        == 403
    )
    assert directory(browser) == before


def test_foreign_user_and_branch_ids_cannot_cross_tenants(staff_http, bank_factory):
    admin, new_browser, login, _ = staff_http
    local, foreign = bank_factory(), bank_factory()
    assert login(admin, local).status_code == 200
    foreign_admin = new_browser()
    assert login(foreign_admin, foreign).status_code == 200
    local_member = create_member(admin)
    before_local = directory(admin)
    before_foreign = directory(foreign_admin)
    for member_id in (str(foreign.admin), str(uuid4())):
        edit = replace_access(admin, member_id, assignment("bank_analyst"), 1)
        retire = deactivate(admin, member_id, 1)
        assert edit.status_code == retire.status_code == 404
        assert edit.json()["code"] == retire.json()["code"] == "NOT_FOUND"
    foreign_plan = assignment("branch_manager", branches=foreign.branches[:1])
    response = admin.post(
        USERS,
        json=create_body("foreign-branch@example.com", foreign_plan),
        headers=mutation_headers(admin),
    )
    assert response.status_code == 403
    assert replace_access(admin, local_member["id"], foreign_plan, 1).status_code == 403
    forged_tenant = create_body("forged@example.com", assignment("viewer")) | {
        "organization_id": str(foreign.id)
    }
    assert admin.post(USERS, json=forged_tenant, headers=mutation_headers(admin)).status_code == 422
    assert directory(admin) == before_local
    assert directory(foreign_admin) == before_foreign


def test_access_change_and_deactivation_invalidate_old_sessions(staff_http, bank_factory):
    browser, new_browser, login, _ = staff_http
    bank = bank_factory()
    assert login(browser, bank).status_code == 200
    member = create_member(browser, plan=assignment("viewer", branches=bank.branches[:1]))
    member_browser = new_browser()
    assert login(member_browser, bank, member["email"], STAFF_PASSWORD).status_code == 200
    old_me = member_browser.get(AUTH + "/me")
    assert old_me.status_code == 200
    assert old_me.json()["branch_ids"] == [str(bank.branches[0])]

    new_plan = assignment("branch_manager", branches=bank.branches[1:])
    update = replace_access(browser, member["id"], new_plan, 1)
    assert update.status_code == 200
    assert update.json() == member | {"assignment": new_plan, "authorization_version": "2"}
    stale = replace_access(browser, member["id"], assignment("viewer"), 1)
    assert stale.status_code == 409
    assert member_browser.get(AUTH + "/me").status_code == 401

    renewed = new_browser()
    assert login(renewed, bank, member["email"], STAFF_PASSWORD).status_code == 200
    new_me = renewed.get(AUTH + "/me")
    assert new_me.status_code == 200
    assert new_me.json()["branch_ids"] == [str(bank.branches[1])]
    assert new_me.json()["roles"] == ["branch_manager"]
    assert new_me.json()["authorization_version"] == 2

    retired = deactivate(browser, member["id"], 2)
    assert retired.status_code == 200
    assert retired.json() == update.json() | {"status": "inactive", "authorization_version": "3"}
    assert renewed.get(AUTH + "/me").status_code == 401
    assert login(new_browser(), bank, member["email"], STAFF_PASSWORD).status_code == 401


def test_last_admin_cannot_be_demoted_or_deactivated(staff_http, bank_factory):
    browser, _, login, _ = staff_http
    bank = bank_factory()
    assert login(browser, bank).status_code == 200
    before = directory(browser)
    assert replace_access(browser, str(bank.admin), assignment("viewer"), 1).status_code == 403
    assert deactivate(browser, str(bank.admin), 1).status_code == 403
    assert directory(browser) == before


@contextmanager
def fail_user_audit(engine, bank):
    name = "staff_audit_fault_" + uuid4().hex
    with engine.begin() as connection:
        # The trigger applies only to this test tenant and its administrator.
        connection.execute(
            text(
                f"CREATE FUNCTION app.{name}() RETURNS trigger LANGUAGE plpgsql AS $$ "
                f"BEGIN IF NEW.organization_id='{bank.id}'::uuid "
                f"AND NEW.actor_id='{bank.admin}'::uuid "
                "AND NEW.action IN ('user.create','user.update') "
                "THEN RAISE EXCEPTION 'Synthetic staff audit outage'; END IF; RETURN NEW; END $$"
            )
        )
        connection.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE INSERT ON app.audit_logs "
                f"FOR EACH ROW EXECUTE FUNCTION app.{name}()"
            )
        )
    try:
        yield
    finally:
        with engine.begin() as connection:
            connection.execute(text(f"DROP TRIGGER {name} ON app.audit_logs"))
            connection.execute(text(f"DROP FUNCTION app.{name}()"))


@pytest.mark.parametrize("operation", ["create", "access", "deactivate"])
def test_staff_audit_failure_rolls_back_the_write(engines, staff_http, bank_factory, operation):
    browser, _, login, _ = staff_http
    bank = bank_factory()
    assert login(browser, bank).status_code == 200
    member = create_member(browser)
    before = directory(browser)
    before_audit = journal(engines, bank)
    with fail_user_audit(engines["migrator"], bank):
        if operation == "create":
            response = browser.post(
                USERS,
                json=create_body("audit-failed@example.com", assignment("viewer")),
                headers=mutation_headers(browser),
            )
        elif operation == "access":
            response = replace_access(
                browser, member["id"], assignment("bank_analyst", branches=bank.branches[:1]), 1
            )
        else:
            response = deactivate(browser, member["id"], 1)
    assert response.status_code == 503
    assert response.json()["code"] == "AUTH_UNAVAILABLE"
    assert "Synthetic staff audit outage" not in response.text
    assert directory(browser) == before
    assert journal(engines, bank) == before_audit


def test_two_writers_with_the_same_version_cannot_both_commit(engines, staff_http, bank_factory):
    first, new_browser, login, _ = staff_http
    bank = bank_factory()
    assert login(first, bank).status_code == 200
    second = new_browser()
    assert login(second, bank).status_code == 200
    member = create_member(first)
    gate = Barrier(2)
    plans = (
        assignment("bank_analyst", branches=bank.branches[:1]),
        assignment("branch_manager", branches=bank.branches[1:]),
    )

    def update(browser, plan):
        headers = mutation_headers(browser)
        gate.wait(timeout=5)
        return browser.put(
            f"{USERS}/{member['id']}/access",
            json={"assignment": plan, "expected_authorization_version": "1"},
            headers=headers,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [
            pool.submit(update, browser, plan)
            for browser, plan in zip((first, second), plans, strict=True)
        ]
        outcomes = [future.result(timeout=10) for future in requests]
    assert sorted(response.status_code for response in outcomes) in ([200, 409], [200, 503])
    winner = next(index for index, response in enumerate(outcomes) if response.status_code == 200)
    assert outcomes[winner].json() == member | {
        "assignment": plans[winner],
        "authorization_version": "2",
    }
    assert replace_access(first, member["id"], plans[1 - winner], 1).status_code == 409
    target = next(row for row in directory(first) if row["id"] == member["id"])
    assert target == outcomes[winner].json()
    updates = [
        event
        for event in journal(engines, bank)
        if event.action == "user.update" and event.resource_id == UUID(member["id"])
    ]
    assert len(updates) == 1
    assert updates[0].actor_id == bank.admin and updates[0].outcome == "succeeded"


def test_staff_permission_denial_does_not_need_exclusive_tenant_lock(
    engines, staff_http, bank_factory
):
    admin, new_browser, login, _ = staff_http
    bank = bank_factory()
    assert login(admin, bank).status_code == 200
    member = create_member(admin, plan=assignment("bank_analyst"))
    analyst = new_browser()
    assert login(analyst, bank, member["email"], STAFF_PASSWORD).status_code == 200
    body = create_body("after-unlock@example.com", assignment("viewer"))
    with tenant_transaction(engines["runtime"], bank.id) as connection:
        assert lock_access_read(connection, bank.id)
        denied = analyst.post(USERS, json=body, headers=mutation_headers(analyst))
        busy = admin.post(USERS, json=body, headers=mutation_headers(admin))
        assert denied.status_code == 403
        assert busy.status_code == 503
    assert admin.post(USERS, json=body, headers=mutation_headers(admin)).status_code == 201


def test_staff_version_round_trips_above_javascript_safe_integer(engines, staff_http, bank_factory):
    browser, _, login, _ = staff_http
    bank = bank_factory()
    assert login(browser, bank).status_code == 200
    member = create_member(browser)
    with tenant_transaction(engines["migrator"], bank.id) as connection:
        connection.execute(
            text("UPDATE app.users SET authorization_version=:version WHERE id=:id"),
            {"version": 9_007_199_254_740_993, "id": UUID(member["id"])},
        )

    stored = next(item for item in directory(browser) if item["id"] == member["id"])
    assert stored["authorization_version"] == "9007199254740993"
    path = f"{USERS}/{member['id']}/access"
    new_plan = assignment("bank_analyst")
    for invalid in (9_007_199_254_740_993, "09007199254740993", "9223372036854775808"):
        response = browser.put(
            path,
            json={"assignment": new_plan, "expected_authorization_version": invalid},
            headers=mutation_headers(browser),
        )
        assert response.status_code == 422

    response = replace_access(browser, member["id"], new_plan, stored["authorization_version"])
    assert response.status_code == 200
    assert response.json() == stored | {
        "assignment": new_plan,
        "authorization_version": "9007199254740994",
    }
