"""Tenant isolation is exercised as real PostgreSQL roles without repository filters."""

from uuid import uuid4

import pytest
from app.db.tenant import tenant_transaction
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError


@pytest.fixture
def tenants(engines):
    records = [(uuid4(), uuid4()), (uuid4(), uuid4())]
    try:
        for organization_id, branch_id in records:
            with tenant_transaction(engines["migrator"], organization_id) as connection:
                connection.execute(
                    text(
                        "INSERT INTO app.organizations (id, slug, name) VALUES (:id, :slug, :name)"
                    ),
                    {
                        "id": organization_id,
                        "slug": "test-" + organization_id.hex,
                        "name": "Тестовый банк",
                    },
                )
                connection.execute(
                    text(
                        "INSERT INTO app.branches (id, organization_id, branch_code, name) "
                        "VALUES (:id, :org, '17', 'Тестовый филиал')"
                    ),
                    {"id": branch_id, "org": organization_id},
                )
        yield records
    finally:
        # Delete only this test's UUIDs, under FORCE RLS; never truncate/reset shared data.
        for organization_id, _ in records:
            with tenant_transaction(engines["migrator"], organization_id) as connection:
                connection.execute(
                    text("DELETE FROM app.branches WHERE organization_id=:id"),
                    {"id": organization_id},
                )
                connection.execute(
                    text("DELETE FROM app.organizations WHERE id=:id"), {"id": organization_id}
                )


@pytest.mark.parametrize("role", ["runtime", "migrator"])
def test_missing_context_denies_even_owner_reads(engines, tenants, role):
    with engines[role].connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM app.organizations")) == 0
        assert connection.scalar(text("SELECT count(*) FROM app.branches")) == 0


@pytest.mark.parametrize("table", ["organizations", "branches"])
def test_policy_and_owner_are_enforced(engines, table):
    with engines["migrator"].connect() as connection:
        row = connection.execute(
            text(
                "SELECT relrowsecurity, relforcerowsecurity, pg_get_userbyid(relowner) "
                "FROM pg_class WHERE oid=to_regclass(:table)"
            ),
            {"table": "app." + table},
        ).one()
        assert row == (True, True, "finsight_migrator")
        policy = connection.execute(
            text(
                "SELECT cmd, roles, qual, with_check FROM pg_policies "
                "WHERE schemaname='app' AND tablename=:table"
            ),
            {"table": table},
        ).one()
        assert policy.cmd == "ALL"
        assert policy.roles == ["public"]
        assert "app.organization_id" in policy.qual
        assert policy.qual == policy.with_check


@pytest.mark.parametrize("index", [0, 1])
def test_unfiltered_select_join_and_lookup_are_tenant_scoped(engines, tenants, index):
    organization_id, branch_id = tenants[index]
    other_id, other_branch = tenants[1 - index]
    with tenant_transaction(engines["runtime"], organization_id) as connection:
        assert connection.scalars(text("SELECT id FROM app.organizations")).all() == [
            organization_id
        ]
        assert connection.scalars(text("SELECT id FROM app.branches")).all() == [branch_id]
        assert connection.execute(
            text(
                "SELECT o.id, b.id FROM app.organizations o "
                "JOIN app.branches b ON b.organization_id=o.id"
            )
        ).all() == [(organization_id, branch_id)]
        assert (
            connection.scalar(
                text("SELECT id FROM app.organizations WHERE id=:id"), {"id": other_id}
            )
            is None
        )
        assert (
            connection.scalar(
                text("SELECT id FROM app.branches WHERE id=:id"), {"id": other_branch}
            )
            is None
        )


def test_runtime_can_modify_own_branch(engines, tenants):
    organization_id, _ = tenants[0]
    with tenant_transaction(engines["runtime"], organization_id) as connection:
        branch_id = connection.scalar(
            text(
                "INSERT INTO app.branches (organization_id, branch_code, name, region) "
                "VALUES (:org, '18', 'Новый филиал', 'Алматы') RETURNING id"
            ),
            {"org": organization_id},
        )
        row = connection.execute(
            text(
                "UPDATE app.branches SET name='Обновлённый филиал' WHERE id=:id "
                "RETURNING name, status, created_at"
            ),
            {"id": branch_id},
        ).one()
        assert row.name == "Обновлённый филиал"
        assert row.status == "active"
        assert row.created_at.utcoffset().total_seconds() == 0
        assert (
            connection.execute(
                text("DELETE FROM app.branches WHERE id=:id"), {"id": branch_id}
            ).rowcount
            == 1
        )


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO app.branches (organization_id, branch_code, name) "
        "VALUES (:other, '18', 'Denied')",
        "UPDATE app.branches SET organization_id=:other WHERE id=:own_branch",
    ],
)
def test_cross_tenant_write_check_rejects_spoofing(engines, tenants, statement):
    own, branch = tenants[0]
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], own) as connection:
            connection.execute(text(statement), {"other": tenants[1][0], "own_branch": branch})
    assert error.value.orig.sqlstate == "42501"


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE app.branches SET name='Denied' WHERE id=:id",
        "DELETE FROM app.branches WHERE id=:id",
    ],
)
def test_hidden_rows_cannot_be_updated_or_deleted(engines, tenants, statement):
    with tenant_transaction(engines["runtime"], tenants[0][0]) as connection:
        assert connection.execute(text(statement), {"id": tenants[1][1]}).rowcount == 0
    with tenant_transaction(engines["runtime"], tenants[1][0]) as connection:
        assert (
            connection.scalar(
                text("SELECT name FROM app.branches WHERE id=:id"), {"id": tenants[1][1]}
            )
            == "Тестовый филиал"
        )


@pytest.mark.parametrize("role", ["runtime", "migrator"])
def test_missing_context_rejects_insert(engines, tenants, role):
    with engines[role].begin() as connection:
        with pytest.raises(DBAPIError) as error:
            connection.execute(
                text(
                    "INSERT INTO app.branches (organization_id, branch_code, name) "
                    "VALUES (:org, '18', 'Denied')"
                ),
                {"org": tenants[0][0]},
            )
        assert error.value.orig.sqlstate == "42501"


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO app.organizations (slug, name) VALUES ('denied', 'Denied')",
        "UPDATE app.organizations SET name='Denied' WHERE id=:org",
        "DELETE FROM app.organizations WHERE id=:org",
        "ALTER TABLE app.branches DISABLE ROW LEVEL SECURITY",
        "TRUNCATE app.branches",
    ],
)
def test_runtime_cannot_provision_org_or_disable_isolation(engines, tenants, statement):
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], tenants[0][0]) as connection:
            connection.execute(text(statement), {"org": tenants[0][0]})
    assert error.value.orig.sqlstate == "42501"


@pytest.mark.parametrize(
    "field,value",
    [
        ("branch_code", "17"),
        ("branch_code", " 18"),
        ("branch_code", ""),
        ("name", "\t\n"),
        ("region", " "),
        ("status", "unknown"),
    ],
)
def test_branch_constraints(engines, tenants, field, value):
    fields = {"branch_code": "18", "name": "Test", "region": None, "status": "active"}
    fields[field] = value
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], tenants[0][0]) as connection:
            connection.execute(
                text(
                    "INSERT INTO app.branches (organization_id, branch_code, name, region, status) "
                    "VALUES (:org, :branch_code, :name, :region, :status)"
                ),
                {"org": tenants[0][0], **fields},
            )
    assert error.value.orig.sqlstate == ("23505" if value == "17" else "23514")


@pytest.mark.parametrize(
    "field,value",
    [
        ("slug", "Uppercase"),
        ("slug", "bad--slug"),
        ("slug", ""),
        ("name", "\t"),
        ("status", "unknown"),
        ("currency", "USD"),
        ("timezone", "UTC"),
    ],
)
def test_organization_constraints(engines, field, value):
    fields = {
        "slug": "test-" + uuid4().hex,
        "name": "Test",
        "status": "active",
        "currency": "KZT",
        "timezone": "Asia/Almaty",
    }
    fields[field] = value
    organization_id = uuid4()
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["migrator"], organization_id) as connection:
            connection.execute(
                text(
                    "INSERT INTO app.organizations (id, slug, name, status, currency, timezone) "
                    "VALUES (:id, :slug, :name, :status, :currency, :timezone)"
                ),
                {"id": organization_id, **fields},
            )
    assert error.value.orig.sqlstate == "23514"


def test_foreign_key_rejects_nonexistent_organization(engines):
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], uuid4()) as connection:
            connection.execute(
                text(
                    "INSERT INTO app.branches (organization_id, branch_code, name) "
                    "VALUES (current_setting('app.organization_id')::uuid, '17', 'Test')"
                )
            )
    assert error.value.orig.sqlstate == "23503"


def test_organization_slug_is_globally_unique_and_parent_delete_is_restricted(engines, tenants):
    other_id = uuid4()
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["migrator"], other_id) as connection:
            connection.execute(
                text("INSERT INTO app.organizations (id, slug, name) VALUES (:id, :slug, 'Test')"),
                {"id": other_id, "slug": "test-" + tenants[0][0].hex},
            )
    assert error.value.orig.sqlstate == "23505"
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["migrator"], tenants[0][0]) as connection:
            connection.execute(
                text("DELETE FROM app.organizations WHERE id=:id"), {"id": tenants[0][0]}
            )
    assert error.value.orig.sqlstate == "23503"


def test_composite_branch_reference_rejects_mixed_tenant_pair(engines, tenants):
    # Uncommitted technical table is rolled back, including its DDL. The owner
    # exercises the composite FK directly, independently of application predicates.
    table = "app.probe_" + uuid4().hex
    with engines["migrator"].connect() as connection:
        transaction = connection.begin()
        try:
            connection.execute(
                text(
                    f"CREATE TABLE {table} (organization_id uuid, branch_id uuid, "
                    "FOREIGN KEY (organization_id, branch_id) "
                    "REFERENCES app.branches (organization_id, id))"
                )
            )
            statement = text(f"INSERT INTO {table} VALUES (:org, :branch)")
            connection.execute(statement, {"org": tenants[0][0], "branch": tenants[0][1]})
            with pytest.raises(DBAPIError) as error:
                with connection.begin_nested():
                    connection.execute(statement, {"org": tenants[0][0], "branch": tenants[1][1]})
            assert error.value.orig.sqlstate == "23503"
        finally:
            transaction.rollback()


@pytest.mark.parametrize("rollback", [False, True])
def test_same_pooled_connection_does_not_retain_tenant(engines, tenants, rollback):
    engine = create_engine(
        engines["runtime"].url, pool_size=1, max_overflow=0, hide_parameters=True
    )
    try:
        with engine.connect() as connection:
            pid = connection.scalar(text("SELECT pg_backend_pid()"))
        try:
            with tenant_transaction(engine, tenants[0][0]) as connection:
                assert connection.scalar(text("SELECT pg_backend_pid()")) == pid
                assert connection.scalar(text("SELECT id FROM app.organizations")) == tenants[0][0]
                if rollback:
                    raise ValueError("Intentional rollback")
        except ValueError:
            assert rollback
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT pg_backend_pid()")) == pid
            assert connection.scalar(text("SELECT count(*) FROM app.branches")) == 0
            assert connection.scalar(text("SELECT count(*) FROM app.organizations")) == 0
        with tenant_transaction(engine, tenants[1][0]) as connection:
            assert connection.scalar(text("SELECT pg_backend_pid()")) == pid
            assert connection.scalar(text("SELECT id FROM app.organizations")) == tenants[1][0]
    finally:
        engine.dispose()


@pytest.mark.parametrize("invalid", [None, "not-a-uuid", "00000000-0000-0000-0000-000000000000"])
def test_context_requires_typed_uuid_without_opening_connection(engines, invalid):
    with pytest.raises(TypeError, match="verified UUID"):
        with tenant_transaction(engines["runtime"], invalid):
            pytest.fail("Invalid context was accepted")
