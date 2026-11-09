"""Dataset metadata and tenant boundaries exercised with real PostgreSQL roles."""

from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from app.db.tenant import tenant_transaction
from app.modules.auth.bootstrap.schemas import BootstrapSpec
from app.modules.auth.bootstrap.service import bootstrap_organization
from pydantic import SecretStr
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

KINDS = (
    "applications",
    "decisions",
    "loans",
    "disbursements",
    "loan_snapshots",
    "customer_loan_links",
    "customer_segments",
    "payment_schedules",
    "payment_obligations",
    "payments",
    "payment_allocations",
    "kpi_targets",
)
STATES = (
    "uploaded",
    "parsing",
    "mapping_required",
    "mapped",
    "validating",
    "validated",
    "rejected",
    "importing",
    "imported",
    "failed",
)
TABLES = ("dataset_versions", "datasets")
SHA256 = "0123456789abcdef" * 4


@dataclass(frozen=True)
class Bank:
    id: UUID
    branches: tuple[UUID, UUID]
    uploader: UUID


@pytest.fixture
def bank_factory(engines, bootstrapped):
    banks = []

    def create_bank():
        result = bootstrap_organization(
            engines["migrator"],
            BootstrapSpec(
                organization_slug="dataset-test-" + uuid4().hex,
                organization_name="Synthetic dataset test bank",
                admin_email="dataset-admin@example.com",
            ),
            SecretStr("Synthetic dataset fixture password"),
        )
        bootstrapped.append(result)
        bank = Bank(result.organization_id, (uuid4(), uuid4()), result.admin_user_id)
        banks.append(bank)
        with tenant_transaction(engines["migrator"], bank.id) as connection:
            connection.execute(
                text(
                    "INSERT INTO app.branches (id, organization_id, branch_code, name) "
                    "VALUES (:id, :org, :code, 'Synthetic dataset branch')"
                ),
                [
                    {"id": branch, "org": bank.id, "code": str(index)}
                    for index, branch in enumerate(bank.branches, start=1)
                ],
            )
        return bank

    try:
        yield create_bank
    finally:
        # Parent identity fixtures are removed by bootstrapped after their datasets.
        for bank in banks:
            with tenant_transaction(engines["migrator"], bank.id) as connection:
                for table in TABLES:
                    if connection.scalar(
                        text("SELECT to_regclass(:table) IS NOT NULL"), {"table": f"app.{table}"}
                    ):
                        connection.execute(
                            text(f"DELETE FROM app.{table} WHERE organization_id = :org"),
                            {"org": bank.id},
                        )


def object_key(organization_id):
    return f"organizations/{organization_id}/objects/{uuid4()}"


def insert_row(connection, table, values):
    # Column and table names are fixed by this file. Field values remain parameters.
    columns = ", ".join(values)
    placeholders = ", ".join(f":{field}" for field in values)
    return (
        connection.execute(
            text(f"INSERT INTO app.{table} ({columns}) VALUES ({placeholders}) RETURNING *"), values
        )
        .mappings()
        .one()
    )


def add_dataset(connection, bank, **overrides):
    values = {
        "organization_id": bank.id,
        "branch_id": bank.branches[0],
        "uploaded_by": bank.uploader,
        "kind": "applications",
    }
    return insert_row(connection, "datasets", values | overrides)


def add_version(connection, dataset, **overrides):
    org = dataset["organization_id"]
    values = {
        "organization_id": org,
        "branch_id": dataset["branch_id"],
        "dataset_id": dataset["id"],
        "ordinal": 1,
        "schema_version": 1,
        "checksum": SHA256,
        "storage_key": object_key(org),
        "file_name": "Заявки ноябрь.csv",
        "size": 0,
    }
    return insert_row(connection, "dataset_versions", values | overrides)


@pytest.fixture
def seeded_dataset(engines, bank_factory):
    bank = bank_factory()
    with tenant_transaction(engines["runtime"], bank.id) as connection:
        dataset = add_dataset(connection, bank)
    return bank, dataset


def test_dataset_version_metadata_defaults_and_exact_round_trip(engines, seeded_dataset):
    bank, dataset = seeded_dataset
    assert isinstance(dataset["id"], UUID)
    assert dataset["organization_id"] == bank.id
    assert dataset["branch_id"] == bank.branches[0]
    assert dataset["uploaded_by"] == bank.uploader
    assert dataset["kind"] == "applications"
    assert dataset["created_at"].utcoffset() == timedelta(0)
    original_key = object_key(bank.id)
    next_key = object_key(bank.id)
    with tenant_transaction(engines["runtime"], bank.id) as connection:
        original = add_version(connection, dataset, storage_key=original_key)
        new = add_version(
            connection,
            dataset,
            ordinal=2,
            schema_version=3,
            mapping_version=4,
            storage_key=next_key,
            file_name="Заявки декабрь.xlsx",
            size=4_294_967_297,
            record_count=9_007_199_254_740_993,
            state="validated",
        )
    with tenant_transaction(engines["runtime"], bank.id) as connection:
        rows = (
            connection.execute(text("SELECT * FROM app.dataset_versions ORDER BY ordinal"))
            .mappings()
            .all()
        )
    assert rows == [original, new]
    assert isinstance(original["id"], UUID) and isinstance(new["id"], UUID)
    assert original["id"] != new["id"]
    for version in rows:
        assert (version["organization_id"], version["branch_id"], version["dataset_id"]) == (
            bank.id,
            bank.branches[0],
            dataset["id"],
        )
        assert version["checksum"] == SHA256
        assert version["created_at"].utcoffset() == timedelta(0)
    assert (
        original["ordinal"],
        original["schema_version"],
        original["mapping_version"],
        original["record_count"],
        original["state"],
        original["size"],
        original["file_name"],
        original["storage_key"],
    ) == (1, 1, None, None, "uploaded", 0, "Заявки ноябрь.csv", original_key)
    assert (
        new["ordinal"],
        new["schema_version"],
        new["mapping_version"],
        new["record_count"],
        new["state"],
        new["size"],
        new["file_name"],
        new["storage_key"],
    ) == (
        2,
        3,
        4,
        9_007_199_254_740_993,
        "validated",
        4_294_967_297,
        "Заявки декабрь.xlsx",
        next_key,
    )


def test_documented_dataset_kinds_and_version_states_are_accepted(engines, bank_factory):
    bank = bank_factory()
    with tenant_transaction(engines["runtime"], bank.id) as connection:
        datasets = [add_dataset(connection, bank, kind=kind) for kind in KINDS]
        versions = [
            add_version(connection, datasets[0], ordinal=index, state=state)
            for index, state in enumerate(STATES, start=1)
        ]
    assert [dataset["kind"] for dataset in datasets] == list(KINDS)
    assert [version["state"] for version in versions] == list(STATES)


def test_dataset_kind_rejects_unregistered_input(engines, bank_factory):
    bank = bank_factory()
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], bank.id) as connection:
            add_dataset(connection, bank, kind="unknown")
    assert error.value.orig.sqlstate == "23514"


@pytest.mark.parametrize(
    "field,value",
    [
        ("ordinal", 0),
        ("schema_version", 0),
        ("mapping_version", 0),
        ("size", -1),
        ("record_count", -1),
        ("checksum", SHA256.upper()),
        ("checksum", SHA256[:-1]),
        ("checksum", "z" + SHA256[1:]),
        ("state", "unknown"),
        ("file_name", ""),
        ("file_name", "  "),
        ("file_name", "."),
        ("file_name", ".."),
        ("file_name", "folder/file.csv"),
        ("file_name", "folder\\file.csv"),
        ("file_name", "bad\tfile.csv"),
        ("file_name", "bad\x7ffile.csv"),
    ],
)
def test_dataset_version_rejects_invalid_metadata(engines, seeded_dataset, field, value):
    bank, dataset = seeded_dataset
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], bank.id) as connection:
            add_version(connection, dataset, **{field: value})
    assert error.value.orig.sqlstate == "23514"


def test_storage_key_requires_the_tenants_exact_object_path(engines, seeded_dataset):
    bank, dataset = seeded_dataset
    prefix = f"organizations/{bank.id}/objects/"
    for invalid in (
        object_key(uuid4()),
        prefix + "AAAAAAAA-AAAA-AAAA-AAAA-AAAAAAAAAAAA",
        prefix + uuid4().hex,
        prefix + str(uuid4())[:-5] + "/more",
        prefix + "../data.csv",
    ):
        with pytest.raises(DBAPIError) as error:
            with tenant_transaction(engines["runtime"], bank.id) as connection:
                add_version(connection, dataset, storage_key=invalid)
        assert error.value.orig.sqlstate == "23514"


def test_version_ordinal_is_unique_per_dataset_and_object_keys_cannot_repeat(
    engines, seeded_dataset
):
    bank, dataset = seeded_dataset
    with tenant_transaction(engines["runtime"], bank.id) as connection:
        first = add_version(connection, dataset)
        other = add_dataset(connection, bank, kind="payments")
        assert add_version(connection, other)["ordinal"] == 1
        for parent, values in (
            (dataset, {"ordinal": 1}),
            (other, {"ordinal": 2, "storage_key": first["storage_key"]}),
        ):
            with pytest.raises(DBAPIError) as error:
                with connection.begin_nested():
                    add_version(connection, parent, **values)
            assert error.value.orig.sqlstate == "23505"


def test_composite_foreign_keys_reject_foreign_branch_uploader_and_dataset(
    engines, bank_factory, seeded_dataset
):
    bank, dataset = seeded_dataset
    other = bank_factory()
    with tenant_transaction(engines["runtime"], bank.id) as connection:
        for overrides in ({"branch_id": other.branches[0]}, {"uploaded_by": other.uploader}):
            with pytest.raises(DBAPIError) as error:
                with connection.begin_nested():
                    add_dataset(connection, bank, **overrides)
            assert error.value.orig.sqlstate == "23503"

        # Both branches belong to bank, but a version must match its dataset's branch.
        with pytest.raises(DBAPIError) as error:
            with connection.begin_nested():
                add_version(connection, dataset, branch_id=bank.branches[1])
        assert error.value.orig.sqlstate == "23503"

    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], other.id) as connection:
            add_version(
                connection,
                dataset,
                organization_id=other.id,
                branch_id=other.branches[0],
                storage_key=object_key(other.id),
            )
    assert error.value.orig.sqlstate == "23503"


@pytest.mark.parametrize("role", ["runtime", "migrator"])
def test_unfiltered_reads_isolate_tenants_and_clear_pooled_context(
    engines, bank_factory, seeded_dataset, role
):
    bank, dataset = seeded_dataset
    other = bank_factory()
    with tenant_transaction(engines["runtime"], bank.id) as connection:
        own_version = add_version(connection, dataset)
    with tenant_transaction(engines["runtime"], other.id) as connection:
        other_dataset = add_dataset(connection, other)
        other_version = add_version(connection, other_dataset)

    engine = create_engine(engines[role].url, pool_size=1, max_overflow=0, hide_parameters=True)
    try:
        with engine.connect() as connection:
            backend = connection.scalar(text("SELECT pg_backend_pid()"))
        for scope, expected, version in (
            (bank, dataset, own_version),
            (other, other_dataset, other_version),
        ):
            with tenant_transaction(engine, scope.id) as connection:
                assert connection.scalars(text("SELECT id FROM app.datasets")).all() == [
                    expected["id"]
                ]
                assert connection.scalars(text("SELECT id FROM app.dataset_versions")).all() == [
                    version["id"]
                ]
            with engine.connect() as connection:
                assert connection.scalar(text("SELECT pg_backend_pid()")) == backend
                assert connection.scalar(text("SELECT count(*) FROM app.datasets")) == 0
                assert connection.scalar(text("SELECT count(*) FROM app.dataset_versions")) == 0
    finally:
        engine.dispose()


@pytest.mark.parametrize("role", ["runtime", "migrator"])
def test_both_roles_reject_inserts_without_matching_tenant_context(
    engines, bank_factory, seeded_dataset, role
):
    bank, dataset = seeded_dataset
    engine = engines[role]
    other = bank_factory()
    for transaction in (engine.begin(), tenant_transaction(engine, other.id)):
        with transaction as connection:
            for insert, parent in ((add_dataset, bank), (add_version, dataset)):
                with pytest.raises(DBAPIError) as error:
                    with connection.begin_nested():
                        insert(connection, parent)
                assert error.value.orig.sqlstate == "42501"


@pytest.mark.parametrize("table", TABLES)
def test_tables_force_rls_and_runtime_grants_only_allow_read_insert(engines, table):
    table = f"app.{table}"
    with engines["migrator"].connect() as connection:
        relation = connection.execute(
            text(
                "SELECT relrowsecurity, relforcerowsecurity, pg_get_userbyid(relowner) "
                "FROM pg_class WHERE oid=to_regclass(:table)"
            ),
            {"table": table},
        ).one()
    assert relation == (True, True, "finsight_migrator")
    with engines["runtime"].connect() as connection:
        for privilege in ("SELECT", "INSERT", "DELETE", "TRUNCATE", "TRIGGER", "MAINTAIN"):
            granted = connection.scalar(
                text("SELECT has_table_privilege(current_user, :table, :privilege)"),
                {"table": table, "privilege": privilege},
            )
            assert granted == (privilege in ("SELECT", "INSERT")), privilege
        for privilege in ("UPDATE", "REFERENCES"):
            assert not connection.scalar(
                text("SELECT has_any_column_privilege(current_user, :table, :privilege)"),
                {"table": table, "privilege": privilege},
            ), privilege
