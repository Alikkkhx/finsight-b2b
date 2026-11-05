"""Operator bootstrap on real PostgreSQL: atomicity, least privilege and races."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from app.db.tenant import tenant_transaction
from app.modules.auth.access.service import current_access
from app.modules.auth.bootstrap.schemas import BootstrapSpec
from app.modules.auth.bootstrap.service import (
    BootstrapConflict,
    BootstrapError,
    BootstrapInputError,
    bootstrap_organization,
)
from app.modules.auth.passwords import verify_password
from pydantic import SecretStr
from sqlalchemy import create_engine, text

PASSWORD = SecretStr(" Синтетический пароль №123 ")


def specification(**changes):
    return BootstrapSpec(
        **(
            dict(
                organization_slug="bootstrap-" + uuid4().hex,
                organization_name="Банк 'Демо'",
                admin_email=" Admin@Example.COM ",
            )
            | changes
        )
    )


def create(engine, created, spec=None, password=PASSWORD):
    result = bootstrap_organization(engine, spec or specification(), password)
    created.append(result)
    return result


def state(engine, result):
    with tenant_transaction(engine, result.organization_id) as c:
        return {
            "organization": c.execute(text("SELECT * FROM app.organizations")).mappings().one(),
            "user": c.execute(text("SELECT * FROM app.users")).mappings().one(),
            "roles": c.execute(text("SELECT code FROM app.roles")).scalars().all(),
            "assignments": c.execute(text("SELECT user_id,role_code FROM app.user_roles")).all(),
            "scope": c.execute(text("SELECT user_id,scope_mode FROM app.user_scope")).all(),
            "permissions": c.execute(text("SELECT * FROM app.user_permissions")).all(),
            "grants": c.execute(text("SELECT * FROM app.user_branch_grants")).all(),
            "branches": c.execute(text("SELECT * FROM app.branches")).all(),
            "audit": c.execute(text("SELECT * FROM app.audit_logs")).mappings().one(),
        }


def test_new_tenant_admin_defaults_audit_and_runtime_scope(engines, bootstrapped, caplog, capsys):
    spec = specification()
    result = create(engines["migrator"], bootstrapped, spec)
    rows = state(engines["migrator"], result)
    org, user, audit = (rows[key] for key in ("organization", "user", "audit"))
    assert (
        org["id"],
        org["slug"],
        org["name"],
        org["status"],
        org["currency"],
        org["timezone"],
    ) == (
        result.organization_id,
        spec.organization_slug,
        spec.organization_name,
        "active",
        "KZT",
        "Asia/Almaty",
    )
    assert (
        user["id"],
        user["normalized_email"],
        user["status"],
        user["authorization_version"],
    ) == (
        result.admin_user_id,
        "admin@example.com",
        "active",
        1,
    )
    assert verify_password(PASSWORD.get_secret_value(), user["password_hash"])
    assert not verify_password(PASSWORD.get_secret_value().strip(), user["password_hash"])
    assert rows["roles"] == ["organization_admin"]
    assert rows["assignments"] == [(result.admin_user_id, "organization_admin")]
    assert rows["scope"] == [(result.admin_user_id, "assigned")]
    assert rows["permissions"] == rows["grants"] == rows["branches"] == []
    assert (
        audit["id"],
        audit["actor_kind"],
        audit["actor_id"],
        audit["action"],
        audit["resource_id"],
        audit["request_id"],
        audit["outcome"],
    ) == (
        result.audit_id,
        "system",
        None,
        "user.create",
        result.admin_user_id,
        result.request_id,
        "succeeded",
    )
    assert set(audit["metadata"]["changed_fields"]) == {
        "normalized_email",
        "password",
        "roles",
        "status",
    }
    with tenant_transaction(engines["runtime"], result.organization_id) as c:
        access = current_access(c, result.organization_id, result.admin_user_id)
        assert access.allows("users:manage")
        assert access.branch_ids == frozenset()
        assert not access.allows("customer_evidence:read")
    with engines["runtime"].connect() as c:
        assert c.scalar(text("SELECT count(*) FROM app.users")) == 0
    output = capsys.readouterr()
    assert PASSWORD.get_secret_value() not in output.out + output.err + caplog.text
    assert user["password_hash"] not in output.out + output.err + caplog.text


def test_repeat_does_not_change_existing_account_or_audit(engines, bootstrapped):
    spec = specification()
    result = create(engines["migrator"], bootstrapped, spec)
    before = state(engines["migrator"], result)
    changed = specification(
        organization_slug=spec.organization_slug,
        organization_name="Different",
        admin_email="different@example.com",
    )
    with pytest.raises(BootstrapConflict, match="^Organization already exists;"):
        bootstrap_organization(engines["migrator"], changed, SecretStr("Different secret password"))
    assert state(engines["migrator"], result) == before


def test_same_email_in_separate_new_tenants_has_independent_identity_and_salt(
    engines, bootstrapped
):
    one, two = [create(engines["migrator"], bootstrapped) for _ in range(2)]
    a, b = [state(engines["migrator"], item)["user"] for item in (one, two)]
    assert one.organization_id != two.organization_id and a["id"] != b["id"]
    assert a["normalized_email"] == b["normalized_email"]
    assert a["password_hash"] != b["password_hash"]
    with tenant_transaction(engines["runtime"], one.organization_id) as c:
        assert not c.scalar(text("SELECT count(*) FROM app.users WHERE id=:id"), {"id": b["id"]})


def test_runtime_connection_cannot_bootstrap_even_with_valid_input(engines, bootstrapped):
    spec = specification()
    with pytest.raises(BootstrapError, match="^Privileged bootstrap connection required$"):
        bootstrap_organization(engines["runtime"], spec, PASSWORD)
    # A successful retry with the SAME globally unique slug proves no orphan organization.
    create(engines["migrator"], bootstrapped, spec)


@pytest.mark.parametrize("invalid", ["", "x" * 14, "x" * 129, "x" * 15 + "\ud800"])
def test_invalid_password_leaves_no_tenant(engines, bootstrapped, invalid):
    spec = specification()
    with pytest.raises(BootstrapInputError, match="^Invalid bootstrap input$"):
        bootstrap_organization(engines["migrator"], spec, SecretStr(invalid))
    create(engines["migrator"], bootstrapped, spec)


@pytest.mark.parametrize("case", ["forged", "plain", "echo", "parameters"])
def test_untrusted_spec_or_unsafe_logging_cannot_write(engines, bootstrapped, case):
    spec = specification()
    engine = engines["migrator"]
    temporary = None
    if case in ("echo", "parameters"):
        temporary = create_engine(
            engine.url, hide_parameters=case != "parameters", echo=case == "echo"
        )
        engine = temporary
    try:
        with pytest.raises(BootstrapInputError):
            bootstrap_organization(
                engine,
                spec.model_copy(update={"organization_slug": "UNSAFE"})
                if case == "forged"
                else spec,
                PASSWORD.get_secret_value() if case == "plain" else PASSWORD,
            )
    finally:
        if temporary is not None:
            temporary.dispose()
    create(engines["migrator"], bootstrapped, spec)


def test_concurrent_bootstrap_has_one_winner_without_overwrite(engines, bootstrapped):
    slug = "race-" + uuid4().hex
    barrier = Barrier(2)

    def run(index):
        spec = specification(organization_slug=slug, admin_email=f"admin{index}@example.com")
        password = SecretStr(f"Synthetic race password {index}")
        barrier.wait(timeout=5)
        try:
            return index, bootstrap_organization(engines["migrator"], spec, password)
        except BootstrapConflict:
            return index, None

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(run, (0, 1)))
    winners = [(index, result) for index, result in outcomes if result is not None]
    assert len(winners) == 1
    index, result = winners[0]
    bootstrapped.append(result)
    user = state(engines["migrator"], result)["user"]
    assert user["normalized_email"] == f"admin{index}@example.com"
    assert verify_password(f"Synthetic race password {index}", user["password_hash"])


def test_real_audit_outage_rolls_back_everything(engines, bootstrapped, caplog, capsys):
    spec = specification()
    name = "bootstrap_fault_" + uuid4().hex
    # Only generated ASCII identifiers/slug enter this test DDL; never operator input.
    with engines["migrator"].begin() as c:
        c.execute(
            text(f"""
            CREATE FUNCTION app.{name}() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF EXISTS(SELECT 1 FROM app.organizations
                    WHERE id=NEW.organization_id AND slug='{spec.organization_slug}') THEN
                    RAISE EXCEPTION 'Synthetic audit outage';
                END IF;
                RETURN NEW;
            END $$
        """)
        )
        c.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE INSERT ON app.audit_logs "
                f"FOR EACH ROW EXECUTE FUNCTION app.{name}()"
            )
        )
    try:
        with pytest.raises(BootstrapError, match="^Bootstrap did not confirm success;") as error:
            bootstrap_organization(engines["migrator"], spec, PASSWORD)
        output = capsys.readouterr()
        assert (
            "Synthetic audit outage" not in str(error.value) + output.out + output.err + caplog.text
        )
        assert (
            PASSWORD.get_secret_value()
            not in str(error.value) + output.out + output.err + caplog.text
        )
    finally:
        with engines["migrator"].begin() as c:
            c.execute(text(f"DROP TRIGGER {name} ON app.audit_logs"))
            c.execute(text(f"DROP FUNCTION app.{name}()"))
    # Would fail on uq_organizations_slug if any partial transaction survived.
    result = create(engines["migrator"], bootstrapped, spec)
    assert state(engines["migrator"], result)["audit"]["id"] == result.audit_id


@pytest.mark.parametrize("isolation", ["AUTOCOMMIT", "REPEATABLE READ"])
def test_real_transactions_restore_pool_state(engines, bootstrapped, isolation):
    engine = create_engine(
        engines["migrator"].url,
        isolation_level=isolation,
        hide_parameters=True,
        pool_size=1,
        max_overflow=0,
    )
    try:
        with engine.connect() as c:
            before = c.execute(
                text(
                    "SELECT pg_backend_pid(),current_setting('lock_timeout'),"
                    "current_setting('statement_timeout')"
                )
            ).one()
        create(engine, bootstrapped)
        with engine.connect() as c:
            assert (
                c.execute(
                    text(
                        "SELECT pg_backend_pid(),current_setting('lock_timeout'),"
                        "current_setting('statement_timeout')"
                    )
                ).one()
                == before
            )
            assert not c.scalar(text("SELECT count(*) FROM app.users"))
            assert not c.scalar(
                text(
                    "SELECT count(*) FROM pg_locks WHERE pid=pg_backend_pid() "
                    "AND locktype='advisory'"
                )
            )
            if isolation == "AUTOCOMMIT":
                assert c.connection.driver_connection.autocommit
            else:
                assert c.get_isolation_level() == isolation
    finally:
        engine.dispose()
