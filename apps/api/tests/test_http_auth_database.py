"""Real credentials, durable rate budgets and HTTP cookie/CSRF contracts on PostgreSQL."""

import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event
from time import monotonic, sleep
from types import SimpleNamespace
from uuid import uuid4

import pytest
from app.core.config import Settings
from app.db.tenant import tenant_transaction
from app.main import create_app
from app.modules.auth.access.repository import lock_organization
from app.modules.auth.bootstrap.schemas import BootstrapSpec
from app.modules.auth.bootstrap.service import bootstrap_organization
from app.modules.auth.http.cookies import cookie_names
from app.modules.auth.http.limiter import RateLimited
from app.modules.auth.http.protocol import client_address
from app.modules.auth.sessions.tokens import FAMILY_SECONDS
from fastapi.testclient import TestClient
from httpx2 import Cookies
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

PASSWORD = "Synthetic HTTP auth password 123"
PEER = "198.51.100.17"
ORIGIN = "https://bank.example"


@pytest.fixture
def auth_case(engines, bootstrapped, probe_credentials):
    bank = bootstrap_organization(
        engines["migrator"],
        BootstrapSpec(
            organization_slug="http-auth-" + uuid4().hex,
            organization_name="Synthetic HTTP bank",
            admin_email="admin@example.com",
        ),
        SecretStr(PASSWORD),
    )
    bootstrapped.append(bank)
    probe_credentials["session_key_file"].write_text(secrets.token_hex(32), encoding="ascii")
    app = create_app(Settings(environment="test", auth_public_origin=ORIGIN, **probe_credentials))
    account_scopes = set()
    with TestClient(app, base_url=ORIGIN, client=(PEER, 50000)) as client:
        data = dict(
            organization_slug="http-auth-" + bank.organization_id.hex,
            email="admin@example.com",
            password=PASSWORD,
        )
        with tenant_transaction(engines["migrator"], bank.organization_id) as c:
            data["organization_slug"] = c.scalar(text("SELECT slug FROM app.organizations"))
        case = {
            "client": client,
            "app": app,
            "bank": bank,
            "data": data,
            "accounts": account_scopes,
        }
        yield case
    limiter = app.state.auth_resources.limiter
    keys = [
        limiter.digest(kind, client_address(PEER))
        for kind in ("csrf_ip", "login_ip", "refresh_ip", "logout_ip", "me_ip")
    ]
    keys += [limiter.digest("login_account", scope) for scope in account_scopes]
    with engines["migrator"].begin() as c:
        c.execute(
            text("DELETE FROM app.auth_rate_limits WHERE key_digest=ANY(:keys)"), {"keys": keys}
        )


def csrf(case):
    response = case["client"].get("/api/v1/auth/csrf")
    assert response.status_code == 200
    return response.json()["csrf_token"]


def sign_in(case, *, changes=None, token=None, origin=ORIGIN):
    payload = case["data"] | (changes or {})
    case["accounts"].add(payload["organization_slug"] + "\0" + payload["email"].strip().lower())
    headers = {"X-CSRF-Token": csrf(case) if token is None else token}
    if origin is not None:
        headers["Origin"] = origin
    return case["client"].post("/api/v1/auth/login", json=payload, headers=headers)


def session_rows(engines, case):
    with tenant_transaction(engines["migrator"], case["bank"].organization_id) as c:
        return (
            c.execute(text("SELECT * FROM app.auth_sessions ORDER BY created_at")).mappings().all()
        )


def test_csrf_recovers_after_api_clock_backstep_without_extending_family(
    engines, auth_case, monkeypatch
):
    case = auth_case
    client = case["client"]
    assert sign_in(case).status_code == 200
    original = session_rows(engines, case)[0]
    names = cookie_names(case["app"].state.settings)
    previous = client.cookies[names.csrf]
    deadline = int(original["expires_at"].timestamp())
    # Isolate the CSRF clock. Do not patch Python's shared time module or the DB clock.
    now = deadline - FAMILY_SECONDS - 1
    monkeypatch.setattr("app.modules.auth.http.protocol.time", SimpleNamespace(time=lambda: now))

    response = client.get("/api/v1/auth/csrf")
    assert response.status_code == 200
    token = response.json()["csrf_token"]
    assert bool(token != previous and client.cookies[names.csrf] == token)
    assert token.split(".")[2:4] == [original["organization_id"].hex, original["id"].hex]
    assert int(token.split(".")[-2]) == deadline - 1
    # Regeneration repairs only CSRF. It does not create a new family or grant access.
    assert client.get("/api/v1/auth/me").status_code == 200
    headers = {"Origin": ORIGIN, "X-CSRF-Token": token}
    assert client.post("/api/v1/auth/refresh", headers=headers).status_code == 200
    rows = session_rows(engines, case)
    assert len(rows) == 1 and rows[0]["expires_at"] == original["expires_at"]
    token = csrf(case)
    assert (
        client.post(
            "/api/v1/auth/logout", headers={"Origin": ORIGIN, "X-CSRF-Token": token}
        ).status_code
        == 200
    )
    assert client.get("/api/v1/auth/me").status_code == 401


def test_http_login_me_cookie_attributes_and_no_bearer_json(engines, auth_case):
    case = auth_case
    response = sign_in(case)
    assert response.status_code == 200 and response.json() == {"status": "authenticated"}
    from http.cookies import SimpleCookie

    parsed = SimpleCookie()
    for header in response.headers.get_list("set-cookie"):
        parsed.load(header)
    names = cookie_names(case["app"].state.settings)
    assert set(parsed) == {names.access, names.refresh, names.csrf}
    for name in parsed:
        assert parsed[name]["secure"] and parsed[name]["path"] == "/"
        assert not parsed[name]["domain"] and parsed[name]["samesite"].lower() == "lax"
        assert bool(parsed[name]["httponly"]) == (name != names.csrf)
    assert 1 <= int(parsed[names.access]["max-age"]) <= 600
    assert 600 < int(parsed[names.refresh]["max-age"]) <= 7 * 86400
    me = case["client"].get("/api/v1/auth/me")
    assert me.status_code == 200
    assert set(me.json()) == {
        "organization_id",
        "user_id",
        "roles",
        "branch_ids",
        "permissions",
        "authorization_version",
    }
    assert me.json()["organization_id"] == str(case["bank"].organization_id)
    assert me.json()["roles"] == ["organization_admin"]
    assert "customer_evidence:read" not in me.json()["permissions"]
    assert len(session_rows(engines, case)) == 1


def test_missing_cookie_cannot_use_bearer_query_or_json(auth_case):
    client = auth_case["client"]
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me?access_token=synthetic-private-marker").status_code == 400
    assert (
        client.get(
            "/api/v1/auth/me", headers={"Authorization": "Bearer synthetic-marker"}
        ).status_code
        == 400
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"organization_slug": "unknown-bank"},
        {"email": "unknown@example.com"},
        {"password": "Synthetic wrong password"},
    ],
)
def test_unknown_org_user_and_wrong_password_have_same_safe_denial(
    engines, auth_case, changes, caplog
):
    response = sign_in(auth_case, changes=changes)
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHENTICATED"
    assert response.json()["message"] == "Authentication required."
    assert response.json()["details"] == []
    assert not session_rows(engines, auth_case)
    for value in (PASSWORD, auth_case["data"]["email"], auth_case["data"]["organization_slug"]):
        assert value not in response.text + caplog.text


@pytest.mark.parametrize("state", ["user", "organization"])
def test_inactive_identity_never_mints_session(engines, auth_case, state):
    with tenant_transaction(engines["migrator"], auth_case["bank"].organization_id) as c:
        c.execute(
            text(
                "UPDATE app."
                + ("users" if state == "user" else "organizations")
                + " SET status='inactive'"
            )
        )
    assert sign_in(auth_case).status_code == 401
    assert not session_rows(engines, auth_case)


@pytest.mark.parametrize(
    "origin,token",
    [
        (None, None),
        ("https://evil.example", None),
        ("null", None),
        (ORIGIN, "forged-csrf"),
    ],
)
def test_origin_and_csrf_gate_before_any_session_creation(engines, auth_case, origin, token):
    response = sign_in(auth_case, origin=origin, token=token)
    assert response.status_code == 403
    assert not session_rows(engines, auth_case)


def test_preauth_csrf_cannot_rotate_an_authenticated_family(auth_case):
    pre = csrf(auth_case)
    assert sign_in(auth_case, token=pre).status_code == 200
    response = auth_case["client"].post(
        "/api/v1/auth/refresh", headers={"Origin": ORIGIN, "X-CSRF-Token": pre}
    )
    assert response.status_code == 403
    assert auth_case["client"].get("/api/v1/auth/me").status_code == 200


def test_actual_http_refresh_reuse_revokes_winners_new_cookies(engines, auth_case):
    case = auth_case
    assert sign_in(case).status_code == 200
    old = Cookies(case["client"].cookies)
    old_csrf = old[cookie_names(case["app"].state.settings).csrf]
    assert (
        case["client"]
        .post("/api/v1/auth/refresh", headers={"Origin": ORIGIN, "X-CSRF-Token": old_csrf})
        .status_code
        == 200
    )
    fresh = Cookies(case["client"].cookies)
    case["client"].cookies = old
    # GET csrf recognizes the proven consumed hash without mutating family state.
    replay_csrf = csrf(case)
    assert session_rows(engines, case)[0]["revoked_at"] is None
    replay = case["client"].post(
        "/api/v1/auth/refresh", headers={"Origin": ORIGIN, "X-CSRF-Token": replay_csrf}
    )
    assert replay.status_code == 401
    assert session_rows(engines, case)[0]["revocation_reason"] == "reuse"
    case["client"].cookies = fresh
    assert case["client"].get("/api/v1/auth/me").status_code == 401


def test_logout_revokes_family_and_clears_every_cookie(engines, auth_case):
    assert sign_in(auth_case).status_code == 200
    token = csrf(auth_case)
    response = auth_case["client"].post(
        "/api/v1/auth/logout", headers={"Origin": ORIGIN, "X-CSRF-Token": token}
    )
    assert response.status_code == 200 and response.json() == {"status": "logged_out"}
    assert session_rows(engines, auth_case)[0]["revocation_reason"] == "logout"
    assert not list(auth_case["client"].cookies)
    assert auth_case["client"].get("/api/v1/auth/me").status_code == 401


def test_second_login_never_reuses_client_supplied_session(engines, auth_case):
    assert sign_in(auth_case).status_code == 200
    first = session_rows(engines, auth_case)[0]["id"]
    assert sign_in(auth_case).status_code == 200
    rows = session_rows(engines, auth_case)
    assert len(rows) == 2 and rows[-1]["id"] != first


@pytest.mark.parametrize(
    "mutation",
    ["oversized", "wrong-media", "query", "duplicate-cookie", "body-on-refresh", "extra-role"],
)
def test_auth_transport_bounds_and_ambiguity_are_rejected(auth_case, mutation):
    client = auth_case["client"]
    token = csrf(auth_case)
    headers = {"Origin": ORIGIN, "X-CSRF-Token": token}
    if mutation == "oversized":
        response = client.post(
            "/api/v1/auth/login",
            content="x" * 8193,
            headers=headers | {"Content-Type": "application/json"},
        )
        assert response.status_code == 413
    elif mutation == "wrong-media":
        response = client.post("/api/v1/auth/login", content="plain", headers=headers)
        assert response.status_code == 400
    elif mutation == "query":
        response = client.post(
            "/api/v1/auth/login?password=synthetic-marker", json=auth_case["data"], headers=headers
        )
        assert response.status_code == 400
    elif mutation == "duplicate-cookie":
        name = cookie_names(auth_case["app"].state.settings).csrf
        response = client.post(
            "/api/v1/auth/login",
            json=auth_case["data"],
            headers=headers | {"Cookie": f"{name}=a; {name}=b"},
        )
        assert response.status_code == 400
    elif mutation == "body-on-refresh":
        response = client.post(
            "/api/v1/auth/refresh", json={"refresh_token": "synthetic-marker"}, headers=headers
        )
        assert response.status_code == 413
    else:
        response = sign_in(auth_case, changes={"roles": ["organization_admin"]})
        assert response.status_code == 422


def test_fixed_account_rate_limit_applies_before_credential_check(auth_case):
    for _ in range(10):
        assert (
            sign_in(auth_case, changes={"password": "Synthetic wrong password"}).status_code == 401
        )
    response = sign_in(auth_case)
    assert response.status_code == 429
    assert 1 <= int(response.headers["retry-after"]) <= 900


def test_forwarded_headers_cannot_bypass_direct_peer_budget(auth_case):
    client = auth_case["client"]
    for i in range(60):
        response = client.get(
            "/api/v1/auth/csrf",
            headers={
                "X-Forwarded-For": f"203.0.113.{i + 1}",
                "Forwarded": f"for=203.0.113.{i + 1}",
            },
        )
        assert response.status_code == 200
    response = client.get("/api/v1/auth/csrf", headers={"X-Forwarded-For": "192.0.2.200"})
    assert response.status_code == 429


@pytest.mark.parametrize("table", ["auth_routes", "auth_rate_limits"])
@pytest.mark.parametrize("operation", ["SELECT * FROM", "DELETE FROM"])
def test_runtime_never_gets_raw_global_auth_tables(engines, table, operation):
    with engines["runtime"].begin() as c:
        with pytest.raises(DBAPIError) as error:
            c.execute(text(f"{operation} app.{table}"))
        assert error.value.orig.sqlstate == "42501"


def test_bounded_lookup_syncs_slug_and_exposes_only_uuid(engines, auth_case):
    engine = engines["runtime"]
    slug = auth_case["data"]["organization_slug"]
    with engine.connect() as c:
        assert (
            c.scalar(text("SELECT app.resolve_auth_organization(:slug)"), {"slug": slug})
            == auth_case["bank"].organization_id
        )
        assert (
            c.scalar(text("SELECT app.resolve_auth_organization(:slug)"), {"slug": "' OR 1=1--"})
            is None
        )
    changed = "renamed-" + uuid4().hex
    with tenant_transaction(engines["migrator"], auth_case["bank"].organization_id) as c:
        c.execute(text("UPDATE app.organizations SET slug=:slug"), {"slug": changed})
    with engine.connect() as c:
        assert c.scalar(text("SELECT app.resolve_auth_organization(:slug)"), {"slug": slug}) is None
        assert (
            c.scalar(text("SELECT app.resolve_auth_organization(:slug)"), {"slug": changed})
            == auth_case["bank"].organization_id
        )


def test_atomic_rate_budget_under_concurrency_and_saturation(engines, auth_case):
    limiter = auth_case["app"].state.auth_resources.limiter
    scope = "independent-concurrency-test"
    digest = limiter.digest("login_account", scope)

    def consume(_):
        try:
            limiter.consume("login_account", scope)
            return True
        except RateLimited:
            return False

    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(consume, range(25)))
        assert sum(results) == 10
        with engines["migrator"].begin() as c:
            assert (
                c.scalar(
                    text("SELECT attempts FROM app.auth_rate_limits WHERE key_digest=:key"),
                    {"key": digest},
                )
                == 11
            )
            c.execute(
                text(
                    "UPDATE app.auth_rate_limits "
                    "SET expires_at=clock_timestamp()-interval '1 second' "
                    "WHERE key_digest=:key"
                ),
                {"key": digest},
            )
        limiter.consume("login_account", scope)
    finally:
        with engines["migrator"].begin() as c:
            c.execute(
                text("DELETE FROM app.auth_rate_limits WHERE key_digest=:key"), {"key": digest}
            )


def test_new_functions_have_fixed_owner_search_path_and_no_public_execute(engines):
    with engines["migrator"].connect() as c:
        values = c.execute(
            text(
                "SELECT proname,prosecdef,proconfig FROM pg_proc "
                "WHERE pronamespace='app'::regnamespace "
                "AND proname IN ('resolve_auth_organization',"
                "'consume_auth_limit','sync_auth_route')"
            )
        ).all()
        assert len(values) == 3
        assert all(row.prosecdef and row.proconfig == ["search_path=pg_catalog"] for row in values)
        assert not c.scalar(
            text(
                "SELECT EXISTS(SELECT 1 FROM pg_proc p, "
                "LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a "
                "WHERE pronamespace='app'::regnamespace "
                "AND proname IN ('resolve_auth_organization',"
                "'consume_auth_limit','sync_auth_route') "
                "AND a.grantee=0 AND a.privilege_type='EXECUTE')"
            )
        )


def test_login_success_audit_failure_rolls_back_whole_session(engines, auth_case):
    from test_sessions_database import audit_fault

    with audit_fault(engines["migrator"], auth_case["bank"], "session.create"):
        assert sign_in(auth_case).status_code == 503
    assert not session_rows(engines, auth_case)
    assert sign_in(auth_case).status_code == 200


def test_expired_signed_access_preserves_refresh_and_csrf_for_recovery(engines, auth_case):
    assert sign_in(auth_case).status_code == 200
    resources = auth_case["app"].state.auth_resources
    names = cookie_names(auth_case["app"].state.settings)
    session = session_rows(engines, auth_case)[0]
    expired = resources.codec.issue_access(
        session["organization_id"],
        session["user_id"],
        session["id"],
        session["authorization_version"],
        datetime.now(UTC) - timedelta(hours=1),
        session["expires_at"],
    )
    client = auth_case["client"]
    before = {name: client.cookies[name] for name in (names.refresh, names.csrf)}
    client.cookies.set(names.access, expired.get_secret_value(), domain="bank.example", path="/")
    assert client.get("/api/v1/auth/me").status_code == 401
    assert {name: client.cookies[name] for name in before} == before
    assert (
        client.post(
            "/api/v1/auth/refresh", headers={"Origin": ORIGIN, "X-CSRF-Token": before[names.csrf]}
        ).status_code
        == 200
    )
    assert client.get("/api/v1/auth/me").status_code == 200


@pytest.mark.parametrize(
    "update",
    [
        "UPDATE app.users SET status='inactive'",
        "UPDATE app.organizations SET status='inactive'",
        "UPDATE app.users SET authorization_version=authorization_version+1",
    ],
)
def test_http_rechecks_current_status_and_authorization_version(engines, auth_case, update):
    assert sign_in(auth_case).status_code == 200
    token = csrf(auth_case)
    with tenant_transaction(engines["migrator"], auth_case["bank"].organization_id) as c:
        c.execute(text(update))
    client = auth_case["client"]
    assert client.get("/api/v1/auth/me").status_code == 401
    assert (
        client.post(
            "/api/v1/auth/refresh", headers={"Origin": ORIGIN, "X-CSRF-Token": token}
        ).status_code
        == 401
    )


def test_login_denial_audit_survives_rollback_and_fails_closed(engines, auth_case):
    assert sign_in(auth_case, changes={"password": "Synthetic wrong password"}).status_code == 401
    org = auth_case["bank"].organization_id
    with tenant_transaction(engines["migrator"], org) as c:
        assert (
            c.scalar(text("SELECT count(*) FROM app.audit_logs WHERE action='access.check'")) == 1
        )
    name = "http_denial_fault_" + uuid4().hex
    with engines["migrator"].begin() as c:
        c.execute(
            text(
                f"CREATE FUNCTION app.{name}() RETURNS trigger LANGUAGE plpgsql AS $$ "
                f"BEGIN IF NEW.organization_id='{org}'::uuid AND NEW.action='access.check' "
                "THEN RAISE EXCEPTION 'Synthetic audit outage'; END IF; RETURN NEW; END $$"
            )
        )
        c.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE INSERT ON app.audit_logs "
                f"FOR EACH ROW EXECUTE FUNCTION app.{name}()"
            )
        )
    try:
        assert (
            sign_in(auth_case, changes={"password": "Synthetic wrong password"}).status_code == 503
        )
        assert not session_rows(engines, auth_case)
    finally:
        with engines["migrator"].begin() as c:
            c.execute(text(f"DROP TRIGGER {name} ON app.audit_logs"))
            c.execute(text(f"DROP FUNCTION app.{name}()"))


def test_password_and_session_share_lock_against_authorization_writer(
    engines, auth_case, monkeypatch
):
    from app.modules.auth.http import service

    original, verified, release, writer_started = service.verify_password, Event(), Event(), Event()

    def pause_after_verify(*args):
        result = original(*args)
        verified.set()
        assert release.wait(timeout=8)
        return result

    monkeypatch.setattr(service, "verify_password", pause_after_verify)
    org = auth_case["bank"].organization_id

    def revoke_identity():
        writer_started.set()
        with tenant_transaction(engines["migrator"], org) as c:
            assert lock_organization(c, org)
            c.execute(text("UPDATE app.users SET authorization_version=authorization_version+1"))

    with ThreadPoolExecutor(max_workers=2) as pool:
        login_future = pool.submit(sign_in, auth_case)
        assert verified.wait(timeout=5)
        writer = pool.submit(revoke_identity)
        try:
            assert writer_started.wait(timeout=2)
            deadline, waiting = monotonic() + 3, False
            while monotonic() < deadline:
                with engines["migrator"].connect() as c:
                    waiting = c.scalar(
                        text(
                            "SELECT EXISTS(SELECT 1 FROM pg_locks "
                            "WHERE locktype='advisory' AND NOT granted)"
                        )
                    )
                if waiting:
                    break
                sleep(0.02)
            assert waiting and not writer.done()
        finally:
            release.set()
        assert login_future.result(timeout=5).status_code == 200
        writer.result(timeout=5)
    assert auth_case["client"].get("/api/v1/auth/me").status_code == 401
