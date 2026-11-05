"""Audit integrity and transaction semantics on real PostgreSQL roles and connections."""

from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest
from app.db.tenant import tenant_transaction
from app.modules.audit.models import AuditLog
from app.modules.audit.schemas import AuditEvent, AuditMetadata
from app.modules.audit.service import AuditWriteError, record_denial, record_success
from app.modules.auth.passwords import hash_password
from sqlalchemy import create_engine, insert, text
from sqlalchemy.exc import DBAPIError


@dataclass(frozen=True)
class Directory:
    organization_id: UUID
    actor_id: UUID
    branch_id: UUID

    def event(self, **changes):
        values = dict(
            organization_id=self.organization_id,
            actor_kind="user",
            actor_id=self.actor_id,
            branch_id=self.branch_id,
            action="user.update",
            resource_type="user",
            resource_id=self.actor_id,
            outcome="succeeded",
            request_id=uuid4(),
            metadata=AuditMetadata(changed_fields=("status",)),
        )
        return AuditEvent(**(values | changes))


@pytest.fixture(scope="session")
def audit_credential_hash():
    return hash_password("Synthetic audit fixture password")


@pytest.fixture
def directories(engines, audit_credential_hash):
    records = [Directory(uuid4(), uuid4(), uuid4()) for _ in range(2)]
    try:
        for record in records:
            with tenant_transaction(engines["migrator"], record.organization_id) as connection:
                connection.execute(
                    text(
                        "INSERT INTO app.organizations (id,slug,name) "
                        "VALUES (:org,:slug,'Audit fixture')"
                    ),
                    {"org": record.organization_id, "slug": "audit-" + record.organization_id.hex},
                )
                connection.execute(
                    text(
                        "INSERT INTO app.users (id,organization_id,normalized_email,password_hash) "
                        "VALUES (:actor,:org,'audit@example.com',:hash)"
                    ),
                    {
                        "org": record.organization_id,
                        "actor": record.actor_id,
                        "hash": audit_credential_hash,
                    },
                )
                connection.execute(
                    text(
                        "INSERT INTO app.branches (id,organization_id,branch_code,name) "
                        "VALUES (:branch,:org,'17','Audit fixture')"
                    ),
                    {"org": record.organization_id, "branch": record.branch_id},
                )
        yield records
    finally:
        for record in records:
            with tenant_transaction(engines["migrator"], record.organization_id) as connection:
                for table in ("audit_logs", "users", "branches"):
                    connection.execute(
                        text(f"DELETE FROM app.{table} WHERE organization_id=:org"),
                        {"org": record.organization_id},
                    )
                connection.execute(
                    text("DELETE FROM app.organizations WHERE id=:org"),
                    {"org": record.organization_id},
                )


def seed_event(engine, record):
    with tenant_transaction(engine, record.organization_id) as connection:
        return record_success(connection, record.event())


def test_success_is_atomic_with_business_commit_or_rollback(engines, directories):
    record = directories[0]
    event = record.event()
    with tenant_transaction(engines["runtime"], record.organization_id) as connection:
        connection.execute(
            text("UPDATE app.users SET status='active' WHERE id=:actor"), {"actor": record.actor_id}
        )
        event_id = record_success(connection, event)
    with tenant_transaction(engines["runtime"], record.organization_id) as connection:
        row = connection.execute(
            text("SELECT * FROM app.audit_logs WHERE id=:id"), {"id": event_id}
        ).one()
        assert row.request_id == event.request_id and row.actor_id == record.actor_id
        assert row.metadata == {"changed_fields": ["status"]}
        assert row.occurred_at.utcoffset().total_seconds() == 0
        assert (
            connection.scalar(
                text("SELECT status FROM app.users WHERE id=:actor"), {"actor": record.actor_id}
            )
            == "active"
        )
    with pytest.raises(ValueError, match="rollback fixture"):
        with tenant_transaction(engines["runtime"], record.organization_id) as connection:
            connection.execute(
                text("UPDATE app.users SET status='inactive' WHERE id=:actor"),
                {"actor": record.actor_id},
            )
            record_success(connection, record.event())
            raise ValueError("rollback fixture")
    with tenant_transaction(engines["runtime"], record.organization_id) as connection:
        assert connection.scalar(text("SELECT count(*) FROM app.audit_logs")) == 1
        assert (
            connection.scalar(
                text("SELECT status FROM app.users WHERE id=:actor"), {"actor": record.actor_id}
            )
            == "active"
        )


def test_denial_uses_another_connection_and_survives_business_rollback(engines, directories):
    record = directories[0]
    denied = record.event(
        action="access.check",
        outcome="denied",
        metadata=AuditMetadata(reason_code="NOT_AUTHORIZED"),
    )
    with pytest.raises(ValueError, match="business rejection"):
        with tenant_transaction(engines["runtime"], record.organization_id) as connection:
            connection.execute(
                text("UPDATE app.users SET status='active' WHERE id=:actor"),
                {"actor": record.actor_id},
            )
            event_id = record_denial(engines["runtime"], denied)
            assert (
                connection.scalar(
                    text("SELECT outcome FROM app.audit_logs WHERE id=:id"), {"id": event_id}
                )
                == "denied"
            )
            raise ValueError("business rejection")
    with tenant_transaction(engines["runtime"], record.organization_id) as connection:
        assert (
            connection.scalar(
                text("SELECT status FROM app.users WHERE id=:actor"), {"actor": record.actor_id}
            )
            == "inactive"
        )
        assert (
            connection.scalar(
                text("SELECT count(*) FROM app.audit_logs WHERE id=:id"), {"id": event_id}
            )
            == 1
        )


@pytest.mark.parametrize("role", ["runtime", "migrator"])
def test_audit_isolation_without_repository_filters(engines, directories, role):
    ids = [seed_event(engines["runtime"], record) for record in directories]
    for record, event_id in zip(directories, ids, strict=True):
        with tenant_transaction(engines[role], record.organization_id) as connection:
            assert connection.scalars(text("SELECT id FROM app.audit_logs")).all() == [event_id]
            assert (
                connection.scalar(
                    text(
                        "SELECT count(*) FROM app.audit_logs a "
                        "JOIN app.users u ON u.id=a.actor_id "
                        "AND u.organization_id=a.organization_id"
                    )
                )
                == 1
            )
    with engines[role].connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM app.audit_logs")) == 0


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE app.audit_logs SET outcome='denied'",
        "DELETE FROM app.audit_logs",
        "TRUNCATE app.audit_logs",
        "ALTER TABLE app.audit_logs DISABLE ROW LEVEL SECURITY",
        "SET ROLE finsight_migrator",
    ],
)
def test_runtime_cannot_modify_or_disable_journal(engines, directories, statement):
    seed_event(engines["runtime"], directories[0])
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], directories[0].organization_id) as connection:
            connection.execute(text(statement))
    assert error.value.orig.sqlstate == "42501"


@pytest.mark.parametrize("column,value", [("id", uuid4()), ("occurred_at", "2000-01-01T00:00:00Z")])
def test_runtime_cannot_forge_server_fields(engines, directories, column, value):
    event = directories[0].event()
    values = event.model_dump(exclude={"metadata"}) | {
        "metadata": {"changed_fields": []},
        column: value,
    }
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], event.organization_id) as connection:
            connection.execute(insert(AuditLog.__table__).values(**values))
    assert error.value.orig.sqlstate == "42501"


@pytest.mark.parametrize("field", ["actor_id", "branch_id"])
def test_composite_references_reject_other_tenant(engines, directories, field):
    record, other = directories
    event = record.event(**{field: getattr(other, field)})
    with pytest.raises(AuditWriteError, match="Audit write failed"):
        with tenant_transaction(engines["runtime"], record.organization_id) as connection:
            record_success(connection, event)


def test_service_rolls_back_on_context_mismatch(engines, directories):
    record, other = directories
    with tenant_transaction(engines["runtime"], record.organization_id) as connection:
        connection.execute(
            text("UPDATE app.users SET status='active' WHERE id=:actor"), {"actor": record.actor_id}
        )
        with pytest.raises(AuditWriteError):
            record_success(connection, other.event())
    with tenant_transaction(engines["runtime"], record.organization_id) as connection:
        assert (
            connection.scalar(
                text("SELECT status FROM app.users WHERE id=:actor"), {"actor": record.actor_id}
            )
            == "inactive"
        )
        assert connection.scalar(text("SELECT count(*) FROM app.audit_logs")) == 0


def test_missing_context_and_raw_cross_tenant_insert_are_denied(engines, directories):
    event = directories[0].event()
    values = event.model_dump(exclude={"metadata"}) | {"metadata": {"changed_fields": []}}
    for context in (None, directories[1].organization_id):
        with pytest.raises(DBAPIError) as error:
            with engines["runtime"].begin() as connection:
                if context:
                    connection.execute(
                        text("SELECT set_config('app.organization_id',:org,true)"),
                        {"org": str(context)},
                    )
                connection.execute(insert(AuditLog.__table__).values(**values))
        assert error.value.orig.sqlstate == "42501"


@pytest.mark.parametrize(
    "metadata",
    [
        {},
        [],
        None,
        {"changed_fields": None},
        {"changed_fields": "status"},
        {"changed_fields": ["raw_password"]},
        {"changed_fields": ["status"] * 7},
        {"changed_fields": [], "email": "private@example.com"},
        {"changed_fields": [], "reason_code": "private text"},
        {"changed_fields": [], "reason_code": None},
    ],
)
def test_raw_sql_cannot_bypass_metadata_guard(engines, directories, metadata):
    event = directories[0].event()
    values = event.model_dump(exclude={"metadata"}) | {"metadata": metadata}
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], event.organization_id) as connection:
            connection.execute(insert(AuditLog.__table__).values(**values))
    assert error.value.orig.sqlstate == "23514"


def test_denial_lock_failure_is_bounded_and_not_reported_as_success(engines, directories):
    record = directories[0]
    event = record.event(
        action="access.check",
        outcome="denied",
        metadata=AuditMetadata(reason_code="NOT_AUTHORIZED"),
    )
    with tenant_transaction(engines["runtime"], record.organization_id) as connection:
        connection.execute(
            text("SELECT id FROM app.users WHERE id=:actor FOR UPDATE"), {"actor": record.actor_id}
        )
        with pytest.raises(AuditWriteError, match="Audit write failed"):
            record_denial(engines["runtime"], event)
    with tenant_transaction(engines["runtime"], record.organization_id) as connection:
        assert connection.scalar(text("SELECT count(*) FROM app.audit_logs")) == 0


@pytest.mark.parametrize("failure", ["invalid_contract", "foreign_actor"])
def test_caught_audit_failure_still_rolls_back_business_change(
    engines, directories, failure, caplog, capsys
):
    record, other = directories
    event = (
        record.event(actor_id=other.actor_id)
        if failure == "foreign_actor"
        else AuditEvent.model_construct(
            **(record.event().model_dump() | {"action": "synthetic-private-marker"})
        )
    )
    with tenant_transaction(engines["runtime"], record.organization_id) as connection:
        connection.execute(
            text("UPDATE app.users SET status='active' WHERE id=:actor"), {"actor": record.actor_id}
        )
        with pytest.raises(AuditWriteError, match="^Audit write failed$") as error:
            record_success(connection, event)
        assert error.value.__suppress_context__
    with tenant_transaction(engines["runtime"], record.organization_id) as connection:
        assert (
            connection.scalar(
                text("SELECT status FROM app.users WHERE id=:actor"), {"actor": record.actor_id}
            )
            == "inactive"
        )
        assert connection.scalar(text("SELECT count(*) FROM app.audit_logs")) == 0
    assert not caplog.records
    output = capsys.readouterr()
    assert output.out == output.err == ""


def test_denial_can_be_written_while_business_sql_is_aborted(engines, directories):
    record = directories[0]
    with tenant_transaction(engines["runtime"], record.organization_id) as connection:
        with pytest.raises(DBAPIError):
            connection.execute(text("SELECT 1/0"))
        event_id = record_denial(
            engines["runtime"],
            record.event(
                action="access.check",
                outcome="denied",
                metadata=AuditMetadata(reason_code="INVALID_STATE"),
            ),
        )
        connection.rollback()
    with tenant_transaction(engines["runtime"], record.organization_id) as connection:
        assert (
            connection.scalar(
                text("SELECT outcome FROM app.audit_logs WHERE id=:id"), {"id": event_id}
            )
            == "denied"
        )


@pytest.mark.parametrize("autocommit", [False, True])
def test_success_rejects_missing_or_autocommit_transaction(engines, directories, autocommit):
    with engines["runtime"].connect() as connection:
        if autocommit:
            connection = connection.execution_options(isolation_level="AUTOCOMMIT")
            connection.begin()
        with pytest.raises(AuditWriteError):
            record_success(connection, directories[0].event())


def test_denial_does_not_leak_tenant_or_timeouts_to_pool(engines, directories):
    engine = create_engine(
        engines["runtime"].url, pool_size=1, max_overflow=0, hide_parameters=True
    )
    try:
        with engine.connect() as connection:
            before = connection.execute(
                text(
                    "SELECT pg_backend_pid(), current_setting('lock_timeout'), "
                    "current_setting('statement_timeout')"
                )
            ).one()
        record_denial(
            engine,
            directories[0].event(
                action="access.check",
                outcome="denied",
                actor_kind="anonymous",
                actor_id=None,
                metadata=AuditMetadata(reason_code="NOT_AUTHENTICATED"),
            ),
        )
        with engine.connect() as connection:
            after = connection.execute(
                text(
                    "SELECT pg_backend_pid(), current_setting('lock_timeout'), "
                    "current_setting('statement_timeout')"
                )
            ).one()
            assert after == before
            assert connection.scalar(text("SELECT count(*) FROM app.audit_logs")) == 0
    finally:
        engine.dispose()


def test_system_actor_does_not_require_fabricated_user(engines, directories):
    record = directories[0]
    with tenant_transaction(engines["runtime"], record.organization_id) as connection:
        event_id = record_success(connection, record.event(actor_kind="system", actor_id=None))
        assert (
            connection.scalar(
                text("SELECT actor_id FROM app.audit_logs WHERE id=:id"), {"id": event_id}
            )
            is None
        )
