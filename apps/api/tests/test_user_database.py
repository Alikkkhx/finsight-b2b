"""Real PostgreSQL account constraints and isolation, independently of HTTP/repository filters."""

from uuid import uuid4

import pytest
from app.db.tenant import tenant_transaction
from app.modules.auth.emails import normalize_email
from app.modules.auth.passwords import hash_password, verify_password
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError


@pytest.fixture(scope="session")
def credential_hash():
    return hash_password("Synthetic database test password")


@pytest.fixture
def accounts(engines, credential_hash):
    records = [(uuid4(), uuid4()), (uuid4(), uuid4())]
    try:
        for organization_id, user_id in records:
            with tenant_transaction(engines["migrator"], organization_id) as connection:
                connection.execute(
                    text(
                        "INSERT INTO app.organizations (id, slug, name) "
                        "VALUES (:id, :slug, 'Test bank')"
                    ),
                    {"id": organization_id, "slug": "test-" + organization_id.hex},
                )
                connection.execute(
                    text(
                        "INSERT INTO app.users "
                        "(id, organization_id, normalized_email, password_hash) "
                        "VALUES (:id, :org, :email, :hash)"
                    ),
                    {
                        "id": user_id,
                        "org": organization_id,
                        "email": normalize_email(" Analyst@EXAMPLE.com "),
                        "hash": credential_hash,
                    },
                )
        yield records
    finally:
        for organization_id, _ in records:
            with tenant_transaction(engines["migrator"], organization_id) as connection:
                connection.execute(
                    text("DELETE FROM app.users WHERE organization_id=:org"),
                    {"org": organization_id},
                )
                connection.execute(
                    text("DELETE FROM app.organizations WHERE id=:org"), {"org": organization_id}
                )


@pytest.mark.parametrize("role", ["runtime", "migrator"])
def test_user_reads_and_joins_are_scoped_in_both_directions(engines, accounts, role):
    for organization_id, user_id in accounts:
        with tenant_transaction(engines[role], organization_id) as connection:
            assert connection.scalars(text("SELECT id FROM app.users")).all() == [user_id]
            assert connection.execute(
                text(
                    "SELECT o.id, u.id FROM app.organizations o "
                    "JOIN app.users u ON u.organization_id=o.id"
                )
            ).all() == [(organization_id, user_id)]
            foreign = accounts[0][1] if user_id != accounts[0][1] else accounts[1][1]
            assert (
                connection.scalar(text("SELECT id FROM app.users WHERE id=:id"), {"id": foreign})
                is None
            )
    with engines[role].begin() as connection:
        assert connection.scalar(text("SELECT count(*) FROM app.users")) == 0


def test_real_user_policy_and_privileges(engines):
    with engines["migrator"].connect() as connection:
        assert connection.execute(
            text(
                "SELECT relrowsecurity, relforcerowsecurity, pg_get_userbyid(relowner) "
                "FROM pg_class WHERE oid='app.users'::regclass"
            )
        ).one() == (True, True, "finsight_migrator")
        policy = connection.execute(
            text(
                "SELECT qual, with_check FROM pg_policies "
                "WHERE schemaname='app' AND tablename='users'"
            )
        ).one()
        assert policy.qual == policy.with_check and "app.organization_id" in policy.qual
    with engines["runtime"].connect() as connection:
        assert (
            connection.scalar(
                text("SELECT has_table_privilege(current_user,'app.users','TRUNCATE')")
            )
            is False
        )
        assert (
            connection.scalar(
                text("SELECT has_table_privilege(current_user,'app.users','REFERENCES')")
            )
            is False
        )


def test_account_roundtrip_defaults_and_own_dml(engines, accounts, credential_hash):
    organization_id, user_id = accounts[0]
    with tenant_transaction(engines["runtime"], organization_id) as connection:
        row = connection.execute(
            text("SELECT * FROM app.users WHERE id=:id"), {"id": user_id}
        ).one()
        assert row.normalized_email == "analyst@example.com"
        assert row.password_hash == credential_hash
        assert verify_password("Synthetic database test password", row.password_hash)
        assert row.status == "inactive" and row.authorization_version == 1
        assert row.created_at.utcoffset().total_seconds() == 0
        new_id = connection.scalar(
            text(
                "INSERT INTO app.users (organization_id, normalized_email, password_hash) "
                "VALUES (:org, 'other@example.com', :hash) RETURNING id"
            ),
            {"org": organization_id, "hash": credential_hash},
        )
        assert (
            connection.execute(
                text("UPDATE app.users SET status='active', authorization_version=2 WHERE id=:id"),
                {"id": new_id},
            ).rowcount
            == 1
        )
        assert (
            connection.execute(text("DELETE FROM app.users WHERE id=:id"), {"id": new_id}).rowcount
            == 1
        )


def test_case_insensitive_email_duplicate_within_tenant(engines, accounts, credential_hash):
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], accounts[0][0]) as connection:
            connection.execute(
                text(
                    "INSERT INTO app.users (organization_id, normalized_email, password_hash) "
                    "VALUES (:org, :email, :hash)"
                ),
                {
                    "org": accounts[0][0],
                    "email": normalize_email("ANALYST@example.com"),
                    "hash": credential_hash,
                },
            )
    assert error.value.orig.sqlstate == "23505"


@pytest.mark.parametrize(
    "email", ["O'Hara@example.com", "First.Last+Risk@example.com", "a_b@example.com"]
)
def test_canonical_email_syntax_agrees_with_database(engines, accounts, credential_hash, email):
    value = normalize_email(email)
    with tenant_transaction(engines["runtime"], accounts[0][0]) as connection:
        actual = connection.scalar(
            text(
                "INSERT INTO app.users (organization_id, normalized_email, password_hash) "
                "VALUES (:org, :email, :hash) RETURNING normalized_email"
            ),
            {"org": accounts[0][0], "email": value, "hash": credential_hash},
        )
        assert actual == value


@pytest.mark.parametrize(
    "field,value,code",
    [
        ("normalized_email", "Upper@example.com", "23514"),
        ("normalized_email", " a@example.com", "23514"),
        ("normalized_email", "a@@example.com", "23514"),
        ("normalized_email", "a..b@example.com", "23514"),
        ("normalized_email", "a@example..com", "23514"),
        ("normalized_email", "a@-example.com", "23514"),
        ("normalized_email", "имя@example.com", "23514"),
        ("normalized_email", "a" * 65 + "@example.com", "23514"),
        ("normalized_email", None, "23502"),
        ("password_hash", "plaintext password", "23514"),
        ("password_hash", "$argon2id$invalid", "23514"),
        ("password_hash", None, "23502"),
        ("status", "unknown", "23514"),
        ("status", None, "23502"),
        ("authorization_version", 0, "23514"),
        ("authorization_version", -1, "23514"),
    ],
)
def test_database_rejects_noncanonical_or_incomplete_accounts(
    engines, accounts, credential_hash, field, value, code
):
    values = {
        "org": accounts[0][0],
        "normalized_email": "other@example.com",
        "password_hash": credential_hash,
        "status": "inactive",
        "authorization_version": 1,
    }
    values[field] = value
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], accounts[0][0]) as connection:
            connection.execute(
                text(
                    "INSERT INTO app.users (organization_id, normalized_email, "
                    "password_hash, status, authorization_version) "
                    "VALUES (:org, :normalized_email, :password_hash, "
                    ":status, :authorization_version)"
                ),
                values,
            )
    assert error.value.orig.sqlstate == code


@pytest.mark.parametrize("role", ["runtime", "migrator"])
def test_user_write_requires_tenant_context(engines, accounts, credential_hash, role):
    with pytest.raises(DBAPIError) as error:
        with engines[role].begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO app.users (organization_id, normalized_email, password_hash) "
                    "VALUES (:org, 'new@example.com', :hash)"
                ),
                {"org": accounts[0][0], "hash": credential_hash},
            )
    assert error.value.orig.sqlstate == "42501"


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE app.users SET normalized_email='denied@example.com' WHERE id=:other_user",
        "DELETE FROM app.users WHERE id=:other_user",
    ],
)
def test_hidden_accounts_cannot_be_modified(engines, accounts, statement):
    with tenant_transaction(engines["runtime"], accounts[0][0]) as connection:
        assert connection.execute(text(statement), {"other_user": accounts[1][1]}).rowcount == 0
    with tenant_transaction(engines["runtime"], accounts[1][0]) as connection:
        assert (
            connection.scalar(
                text("SELECT normalized_email FROM app.users WHERE id=:id"), {"id": accounts[1][1]}
            )
            == "analyst@example.com"
        )


@pytest.mark.parametrize("move", [False, True])
def test_user_tenant_spoofing_is_denied(engines, accounts, credential_hash, move):
    statement = (
        "UPDATE app.users SET organization_id=:other WHERE id=:own"
        if move
        else "INSERT INTO app.users (organization_id, normalized_email, password_hash) "
        "VALUES (:other, 'other@example.com', :hash)"
    )
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], accounts[0][0]) as connection:
            connection.execute(
                text(statement),
                {"other": accounts[1][0], "own": accounts[0][1], "hash": credential_hash},
            )
    assert error.value.orig.sqlstate == "42501"


def test_user_foreign_key_requires_existing_organization(engines, credential_hash):
    missing = uuid4()
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], missing) as connection:
            connection.execute(
                text(
                    "INSERT INTO app.users (organization_id, normalized_email, password_hash) "
                    "VALUES (:org, 'other@example.com', :hash)"
                ),
                {"org": missing, "hash": credential_hash},
            )
    assert error.value.orig.sqlstate == "23503"
