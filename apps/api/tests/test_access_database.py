"""RBAC invariants on real PostgreSQL, including races, direct SQL and journal faults."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Barrier, Event, Thread
from time import monotonic, sleep
from uuid import UUID, uuid4

import pytest
from app.db.tenant import tenant_transaction
from app.modules.auth.access.repository import lock_key
from app.modules.auth.access.schemas import AccessAssignment, AccessChange, AccessSubject
from app.modules.auth.access.service import (
    AccessConflict,
    AccessControlError,
    AccessDenied,
    current_access,
    deactivate_user,
    replace_user_access,
    require_access,
)
from app.modules.auth.passwords import hash_password
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

TABLES = ("roles", "user_roles", "user_scope", "user_branch_grants", "user_permissions")


@dataclass(frozen=True)
class Bank:
    org: UUID
    admins: tuple[UUID, UUID]
    member: UUID
    branches: tuple[UUID, UUID]


@pytest.fixture(scope="session")
def access_hash():
    return hash_password("Synthetic access fixture password")


@pytest.fixture
def banks(engines, access_hash):
    records = [Bank(uuid4(), (uuid4(), uuid4()), uuid4(), (uuid4(), uuid4())) for _ in range(2)]
    try:
        for bank in records:
            with tenant_transaction(engines["migrator"], bank.org) as c:
                c.execute(
                    text(
                        "INSERT INTO app.organizations(id,slug,name) "
                        "VALUES(:id,:slug,'RBAC fixture')"
                    ),
                    {"id": bank.org, "slug": "rbac-" + bank.org.hex},
                )
                for i, user in enumerate((*bank.admins, bank.member)):
                    c.execute(
                        text(
                            "INSERT INTO app.users"
                            "(id,organization_id,normalized_email,password_hash,status) "
                            "VALUES(:id,:org,:email,:hash,'active')"
                        ),
                        {
                            "id": user,
                            "org": bank.org,
                            "email": f"staff{i}@example.com",
                            "hash": access_hash,
                        },
                    )
                for i, branch in enumerate(bank.branches):
                    c.execute(
                        text(
                            "INSERT INTO app.branches(id,organization_id,branch_code,name) "
                            "VALUES(:id,:org,:code,'RBAC fixture')"
                        ),
                        {"id": branch, "org": bank.org, "code": str(i + 1)},
                    )
                c.execute(
                    text(
                        "INSERT INTO app.roles(organization_id,code) "
                        "VALUES(:org,'organization_admin')"
                    ),
                    {"org": bank.org},
                )
                for admin in bank.admins:
                    c.execute(
                        text(
                            "INSERT INTO app.user_roles(organization_id,user_id,role_code) "
                            "VALUES(:org,:id,'organization_admin')"
                        ),
                        {"org": bank.org, "id": admin},
                    )
        yield records
    finally:
        for bank in records:
            with tenant_transaction(engines["migrator"], bank.org) as c:
                for table in (
                    "user_permissions",
                    "user_branch_grants",
                    "user_scope",
                    "user_roles",
                    "roles",
                    "audit_logs",
                    "users",
                    "branches",
                ):
                    # Static fixture table allowlist; cleanup only this fixture's tenant UUID.
                    c.execute(
                        text(f"DELETE FROM app.{table} WHERE organization_id=:org"),
                        {"org": bank.org},
                    )
                c.execute(text("DELETE FROM app.organizations WHERE id=:org"), {"org": bank.org})


def version(engine, bank, user=None):
    with tenant_transaction(engine, bank.org) as c:
        return c.scalar(
            text("SELECT authorization_version FROM app.users WHERE id=:id"),
            {"id": user or bank.member},
        )


def command(engine, bank, *, actor=None, target=None, plan=None, expected=None):
    return AccessChange(
        organization_id=bank.org,
        actor_id=actor or bank.admins[0],
        target_user_id=target or bank.member,
        request_id=uuid4(),
        expected_authorization_version=(
            version(engine, bank, target) if expected is None else expected
        ),
        assignment=plan or AccessAssignment(),
    )


def assign(engine, bank, **plan):
    return replace_user_access(engine, command(engine, bank, plan=AccessAssignment(**plan)))


def snapshot(engine, bank, user=None):
    with tenant_transaction(engine, bank.org) as c:
        return current_access(c, bank.org, user or bank.member)


def journal(engine, bank):
    with tenant_transaction(engine, bank.org) as c:
        return c.execute(
            text(
                "SELECT actor_kind,actor_id,action,outcome,resource_id,metadata "
                "FROM app.audit_logs ORDER BY occurred_at,id"
            )
        ).all()


def test_default_is_no_access_and_admin_role_has_no_implicit_customer_grant(engines, banks):
    bank = banks[0]
    empty = snapshot(engines["runtime"], bank)
    assert empty.roles == empty.branch_ids == empty.permissions == frozenset()
    admin = snapshot(engines["runtime"], bank, bank.admins[0])
    assert admin.branch_ids == frozenset(bank.branches)
    assert admin.allows("users:manage") and not admin.allows(
        "customer_evidence:read", bank.branches
    )


@pytest.mark.parametrize(
    "role,manage,imports,creates",
    [
        ("organization_admin", True, True, True),
        ("bank_analyst", False, True, True),
        ("branch_manager", False, False, True),
        ("viewer", False, False, False),
    ],
)
def test_role_matrix_from_real_assignments(engines, banks, role, manage, imports, creates):
    bank = banks[0]
    assign(
        engines["runtime"], bank, roles=(role,), branch_ids=(() if manage else (bank.branches[0],))
    )
    access = snapshot(engines["runtime"], bank)
    assert access.allows("users:manage") == manage
    assert access.allows("data:import", (bank.branches[0],)) == imports
    assert access.allows("reports:create", (bank.branches[0],)) == creates
    assert access.allows("analytics:read", (bank.branches[0],))
    assert not access.allows("customer_evidence:read", (bank.branches[0],))
    assert not access.allows("analytics:read", (banks[1].branches[0],))
    if not manage:
        assert not access.allows("analytics:read", bank.branches)


@pytest.mark.parametrize("role", ["bank_analyst", "viewer"])
def test_all_is_explicit_and_resolves_current_branch_ids(engines, banks, role):
    bank = banks[0]
    assign(engines["runtime"], bank, roles=(role,))
    assert not snapshot(engines["runtime"], bank).branch_ids
    assign(engines["runtime"], bank, roles=(role,), scope_mode="all")
    before = snapshot(engines["runtime"], bank)
    assert before.branch_ids == frozenset(bank.branches)
    new = uuid4()
    with tenant_transaction(engines["migrator"], bank.org) as c:
        c.execute(
            text(
                "INSERT INTO app.branches(id,organization_id,branch_code,name) "
                "VALUES(:id,:org,'new','Historical branch')"
            ),
            {"id": new, "org": bank.org},
        )
    assert new not in before.branch_ids
    assert new in snapshot(engines["runtime"], bank).branch_ids


def test_customer_detail_union_and_historical_branch_keep_the_scope(engines, banks):
    bank = banks[0]
    with tenant_transaction(engines["migrator"], bank.org) as c:
        c.execute(
            text("UPDATE app.branches SET status='inactive' WHERE id=:id"), {"id": bank.branches[0]}
        )
    assign(
        engines["runtime"],
        bank,
        roles=("viewer", "bank_analyst"),
        branch_ids=(bank.branches[0],),
        permissions=("customer_evidence:read",),
    )
    with tenant_transaction(engines["runtime"], bank.org) as c:
        access = require_access(
            c, bank.org, bank.member, "customer_evidence:read", (bank.branches[0],)
        )
        assert access.branch_ids == frozenset({bank.branches[0]})
        for scope in ((), bank.branches, (banks[1].branches[0],)):
            with pytest.raises(AccessDenied):
                require_access(c, bank.org, bank.member, "customer_evidence:read", scope)
    # Combined Admin/Manager gets tenant access from Admin, without an explicit all grant.
    assign(engines["runtime"], bank, roles=("organization_admin", "branch_manager"))
    assert snapshot(engines["runtime"], bank).branch_ids == frozenset(bank.branches)


@pytest.mark.parametrize("role", ["bank_analyst", "branch_manager", "viewer"])
def test_non_administrators_cannot_self_escalate_and_denial_is_durable(engines, banks, role):
    bank = banks[0]
    assign(engines["runtime"], bank, roles=(role,), branch_ids=(bank.branches[0],))
    prior = version(engines["runtime"], bank)
    with pytest.raises(AccessDenied, match="^Access denied$"):
        replace_user_access(
            engines["runtime"],
            command(
                engines["runtime"],
                bank,
                actor=bank.member,
                plan=AccessAssignment(roles=("organization_admin",)),
            ),
        )
    assert version(engines["runtime"], bank) == prior
    access = snapshot(engines["runtime"], bank)
    assert access.roles == frozenset({role})
    event = journal(engines["runtime"], bank)[-1]
    assert (event.actor_id, event.action, event.outcome) == (bank.member, "access.check", "denied")
    assert event.metadata == {"changed_fields": [], "reason_code": "NOT_AUTHORIZED"}


@pytest.mark.parametrize("kind", ["actor", "target", "branch", "missing_actor", "missing_target"])
def test_cross_tenant_or_missing_references_fail_without_leaking_existence(engines, banks, kind):
    bank, foreign = banks
    plan = AccessAssignment(
        roles=("viewer",),
        branch_ids=(foreign.branches[0] if kind == "branch" else bank.branches[0],),
    )
    actor = (
        foreign.admins[0]
        if kind == "actor"
        else uuid4()
        if kind == "missing_actor"
        else bank.admins[0]
    )
    target = (
        foreign.member if kind == "target" else uuid4() if kind == "missing_target" else bank.member
    )
    request = command(engines["runtime"], bank, actor=actor, target=target, plan=plan, expected=1)
    with pytest.raises(AccessDenied, match="^Access denied$"):
        replace_user_access(engines["runtime"], request)
    assert version(engines["runtime"], bank) == 1
    assert version(engines["runtime"], foreign) == 1
    event = journal(engines["runtime"], bank)[-1]
    assert event.outcome == "denied" and event.resource_id == target
    assert event.actor_kind == ("anonymous" if kind in ("actor", "missing_actor") else "user")


@pytest.mark.parametrize("inactive", ["user", "organization"])
def test_inactive_principals_have_no_rights(engines, banks, inactive):
    bank = banks[0]
    table, record = ("users", bank.admins[0]) if inactive == "user" else ("organizations", bank.org)
    with tenant_transaction(engines["migrator"], bank.org) as c:
        c.execute(text(f"UPDATE app.{table} SET status='inactive' WHERE id=:id"), {"id": record})
    with pytest.raises(AccessDenied):
        snapshot(engines["runtime"], bank, bank.admins[0])
    with pytest.raises(AccessDenied):
        assign(engines["runtime"], bank, roles=("viewer",))
    assert journal(engines["runtime"], bank)[-1].outcome == "denied"


def test_success_noop_revoke_and_stale_write_are_atomic_and_audited(engines, banks):
    bank = banks[0]
    engine = engines["runtime"]
    plan = AccessAssignment(
        roles=("bank_analyst", "viewer"),
        branch_ids=bank.branches,
        permissions=("customer_evidence:read",),
    )
    result = replace_user_access(engine, command(engine, bank, plan=plan))
    assert result.changed and result.authorization_version == 2 and result.audit_id
    event = journal(engine, bank)[-1]
    assert event.action == "user.update" and event.outcome == "succeeded"
    assert event.metadata == {"changed_fields": ["roles", "branch_grants", "permissions"]}
    reordered = plan.model_copy(
        update={
            "roles": tuple(reversed(plan.roles)),
            "branch_ids": tuple(reversed(plan.branch_ids)),
        }
    )
    noop = replace_user_access(engine, command(engine, bank, plan=reordered))
    assert not noop.changed and noop.authorization_version == 2 and noop.audit_id is None
    assert len(journal(engine, bank)) == 1
    stale = command(engine, bank, plan=plan)  # Version 2 before revocation.
    revoked = assign(engine, bank, roles=("viewer",), branch_ids=(bank.branches[0],))
    assert revoked.authorization_version == 3
    with tenant_transaction(engine, bank.org) as c:
        for capability, scope in (
            ("customer_evidence:read", (bank.branches[0],)),
            ("analytics:read", (bank.branches[1],)),
        ):
            with pytest.raises(AccessDenied):
                require_access(c, bank.org, bank.member, capability, scope)
    with pytest.raises(AccessConflict, match="^Access update conflict$"):
        replace_user_access(engine, stale)
    assert version(engine, bank) == 3
    assert journal(engine, bank)[-1].metadata["reason_code"] == "INVALID_STATE"


@pytest.mark.parametrize("operation", ["demote", "deactivate"])
def test_last_active_admin_is_protected_including_inactive_admin_rows(engines, banks, operation):
    bank = banks[0]
    engine = engines["runtime"]
    # An inactive admin must not count towards the last-active-admin invariant.
    with tenant_transaction(engines["migrator"], bank.org) as c:
        c.execute(
            text("UPDATE app.users SET status='inactive' WHERE id=:id"), {"id": bank.admins[1]}
        )
    cmd = command(engine, bank, target=bank.admins[0], plan=AccessAssignment(roles=("viewer",)))
    with pytest.raises(AccessDenied):
        if operation == "demote":
            replace_user_access(engine, cmd)
        else:
            deactivate_user(engine, AccessSubject(**cmd.model_dump(exclude={"assignment"})))
    assert version(engine, bank, bank.admins[0]) == 1
    assert snapshot(engine, bank, bank.admins[0]).allows("users:manage")
    assert journal(engine, bank)[-1].metadata["reason_code"] == "INVALID_STATE"


def test_deactivation_revokes_access_increments_once_and_has_noop(engines, banks):
    bank = banks[0]
    engine = engines["runtime"]
    assign(engine, bank, roles=("viewer",), scope_mode="all")
    subject = AccessSubject(**command(engine, bank).model_dump(exclude={"assignment"}))
    result = deactivate_user(engine, subject)
    assert result.changed and result.authorization_version == 3
    assert journal(engine, bank)[-1].metadata == {"changed_fields": ["status"]}
    with pytest.raises(AccessDenied):
        snapshot(engine, bank)
    noop = deactivate_user(engine, subject.model_copy(update={"expected_authorization_version": 3}))
    assert not noop.changed and noop.authorization_version == 3
    assert len(journal(engine, bank)) == 2


@pytest.mark.parametrize("table", TABLES)
@pytest.mark.parametrize("role", ["runtime", "migrator"])
def test_raw_sql_tenant_rls_and_owner_force(engines, banks, table, role):
    for bank in banks:
        assign(
            engines["runtime"],
            bank,
            roles=("bank_analyst",),
            branch_ids=(bank.branches[0],),
            permissions=("customer_evidence:read",),
        )
    for bank in banks:
        with tenant_transaction(engines[role], bank.org) as c:
            assert set(c.scalars(text(f"SELECT organization_id FROM app.{table}"))) == {bank.org}
            if table != "roles":
                assert (
                    c.scalar(
                        text(
                            f"SELECT count(*) FROM app.{table} g JOIN app.users u "
                            "ON u.id=g.user_id AND u.organization_id=g.organization_id"
                        )
                    )
                    > 0
                )
    with engines[role].connect() as c:
        assert c.scalar(text(f"SELECT count(*) FROM app.{table}")) == 0
        policy = c.execute(
            text(
                "SELECT relrowsecurity,relforcerowsecurity FROM pg_class "
                "WHERE oid=to_regclass(:name)"
            ),
            {"name": "app." + table},
        ).one()
        assert policy == (True, True)


@pytest.mark.parametrize(
    "table,columns,values",
    [
        ("roles", "organization_id,code", ":org,'viewer'"),
        ("user_roles", "organization_id,user_id,role_code", ":org,:admin,'organization_admin'"),
        ("user_scope", "organization_id,user_id", ":org,:admin"),
        ("user_branch_grants", "organization_id,user_id,branch_id", ":org,:admin,:branch"),
        (
            "user_permissions",
            "organization_id,user_id,permission_code",
            ":org,:admin,'customer_evidence:read'",
        ),
    ],
)
def test_missing_context_and_foreign_inserts_fail(engines, banks, table, columns, values):
    bank, foreign = banks
    for context in (None, bank.org):
        with pytest.raises(DBAPIError) as error:
            with engines["runtime"].begin() as c:
                if context:
                    c.execute(
                        text("SELECT set_config('app.organization_id',:org,true)"),
                        {"org": str(context)},
                    )
                c.execute(
                    text(f"INSERT INTO app.{table}({columns}) VALUES({values})"),
                    {"org": foreign.org, "admin": foreign.member, "branch": foreign.branches[0]},
                )
        assert error.value.orig.sqlstate == "42501"


@pytest.mark.parametrize(
    "table,column,value",
    [
        ("user_roles", "user_id", "foreign_user"),
        ("user_scope", "user_id", "foreign_user"),
        ("user_branch_grants", "branch_id", "foreign_branch"),
        ("user_permissions", "user_id", "foreign_user"),
    ],
)
def test_composite_foreign_keys_block_cross_tenant_links(engines, banks, table, column, value):
    bank, foreign = banks
    fields = {
        "user_roles": ("organization_id,user_id,role_code", ":org,:user,'organization_admin'"),
        "user_scope": ("organization_id,user_id", ":org,:user"),
        "user_branch_grants": ("organization_id,user_id,branch_id", ":org,:user,:branch"),
        "user_permissions": (
            "organization_id,user_id,permission_code",
            ":org,:user,'customer_evidence:read'",
        ),
    }
    columns, placeholders = fields[table]
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], bank.org) as c:
            c.execute(
                text(f"INSERT INTO app.{table}({columns}) VALUES({placeholders})"),
                {
                    "org": bank.org,
                    "user": foreign.member if value == "foreign_user" else bank.member,
                    "branch": foreign.branches[0]
                    if value == "foreign_branch"
                    else bank.branches[0],
                },
            )
    assert error.value.orig.sqlstate == "23503"


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE app.roles SET code='viewer'",
        "DELETE FROM app.roles",
        "UPDATE app.user_scope SET scope_mode='all'",
        "UPDATE app.user_roles SET role_code='viewer'",
        "TRUNCATE app.user_permissions",
        "ALTER TABLE app.user_branch_grants DISABLE ROW LEVEL SECURITY",
    ],
)
def test_runtime_cannot_change_catalog_or_escalate_database_privileges(engines, banks, statement):
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], banks[0].org) as c:
            c.execute(text(statement))
    assert error.value.orig.sqlstate == "42501"


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO app.roles(organization_id,code) VALUES(:org,'platform_admin')",
        "INSERT INTO app.user_scope(organization_id,user_id,scope_mode) VALUES(:org,:user,'ANY')",
        "INSERT INTO app.user_permissions(organization_id,user_id,permission_code) "
        "VALUES(:org,:user,'users:manage')",
    ],
)
def test_sql_bypass_cannot_introduce_unsupported_policy_codes(engines, banks, statement):
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], banks[0].org) as c:
            c.execute(text(statement), {"org": banks[0].org, "user": banks[0].member})
    assert error.value.orig.sqlstate == "23514"


@pytest.mark.parametrize("tamper", ["viewer_detail", "manager_all"])
def test_inconsistent_raw_assignments_are_fail_closed(engines, banks, tamper):
    bank = banks[0]
    assign(
        engines["runtime"],
        bank,
        roles=(("viewer",) if tamper == "viewer_detail" else ("branch_manager",)),
    )
    with tenant_transaction(engines["migrator"], bank.org) as c:
        if tamper == "viewer_detail":
            c.execute(
                text(
                    "INSERT INTO app.user_permissions(organization_id,user_id,permission_code) "
                    "VALUES(:org,:user,'customer_evidence:read')"
                ),
                {"org": bank.org, "user": bank.member},
            )
        else:
            c.execute(
                text("UPDATE app.user_scope SET scope_mode='all' WHERE user_id=:user"),
                {"user": bank.member},
            )
    with pytest.raises(AccessDenied):
        snapshot(engines["runtime"], bank)


@pytest.mark.parametrize("autocommit", [False, True])
def test_reader_requires_matching_normal_tenant_transaction(engines, banks, autocommit):
    bank = banks[0]
    with engines["runtime"].connect() as c:
        if autocommit:
            c = c.execution_options(isolation_level="AUTOCOMMIT")
            c.begin()
        with pytest.raises(AccessDenied):
            current_access(c, bank.org, bank.admins[0])
    with tenant_transaction(engines["runtime"], banks[1].org) as c:
        with pytest.raises(AccessDenied):
            current_access(c, bank.org, bank.admins[0])


@pytest.mark.parametrize("operation", ["replace", "deactivate", "denial"])
def test_real_audit_failure_rolls_back_entire_change(engines, banks, operation, caplog, capsys):
    bank = banks[0]
    engine = engines["runtime"]
    assign(
        engine,
        bank,
        roles=("bank_analyst",),
        branch_ids=(bank.branches[0],),
        permissions=("customer_evidence:read",),
    )
    before = snapshot(engine, bank)
    name = "probe_audit_fault_" + uuid4().hex
    # Real database fault scoped to this fixture's resource; not a mocked audit writer.
    with engines["migrator"].begin() as c:
        c.execute(
            text(
                f"CREATE FUNCTION app.{name}() RETURNS trigger LANGUAGE plpgsql AS $$ "
                "BEGIN RAISE EXCEPTION 'Synthetic journal outage'; END; $$"
            )
        )
        c.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE INSERT ON app.audit_logs FOR EACH ROW "
                f"WHEN (NEW.resource_id='{bank.member}'::uuid) EXECUTE FUNCTION app.{name}()"
            )
        )
    try:
        cmd = command(
            engine,
            bank,
            actor=(bank.member if operation == "denial" else None),
            plan=AccessAssignment(roles=("viewer",), branch_ids=(bank.branches[1],)),
        )
        with pytest.raises(AccessControlError, match="^Access update failed$") as error:
            if operation == "deactivate":
                deactivate_user(engine, AccessSubject(**cmd.model_dump(exclude={"assignment"})))
            else:
                replace_user_access(engine, cmd)
        assert type(error.value) is AccessControlError and error.value.__suppress_context__
        assert snapshot(engine, bank) == before
        assert len(journal(engine, bank)) == 1
        assert not caplog.records
        captured = capsys.readouterr()
        assert captured.out == captured.err == ""
    finally:
        with engines["migrator"].begin() as c:
            c.execute(text(f"DROP TRIGGER {name} ON app.audit_logs"))
            c.execute(text(f"DROP FUNCTION app.{name}()"))


@pytest.mark.parametrize("operation", ["demote", "deactivate"])
def test_concurrent_admin_demotions_use_tenant_mutex_and_fresh_snapshot(engines, banks, operation):
    bank = banks[0]
    label = "rbac-race-" + uuid4().hex
    race_engine = create_engine(
        engines["runtime"].url,
        hide_parameters=True,
        isolation_level="REPEATABLE READ",
        connect_args={"application_name": label, "connect_timeout": 5},
    )
    ready = Barrier(3)

    def demote(admin):
        request = AccessChange(
            organization_id=bank.org,
            actor_id=admin,
            target_user_id=admin,
            request_id=uuid4(),
            expected_authorization_version=1,
            assignment=AccessAssignment(roles=("viewer",)),
        )
        ready.wait(timeout=5)
        try:
            if operation == "demote":
                replace_user_access(race_engine, request)
            else:
                deactivate_user(
                    race_engine, AccessSubject(**request.model_dump(exclude={"assignment"}))
                )
            return "changed"
        except AccessDenied:
            return "denied"

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            with tenant_transaction(engines["runtime"], bank.org) as holder:
                holder.execute(
                    text("SELECT pg_advisory_xact_lock(CAST(:key AS bigint))"),
                    {"key": lock_key(bank.org)},
                )
                futures = [pool.submit(demote, admin) for admin in bank.admins]
                ready.wait(timeout=5)
                deadline = monotonic() + 2
                waiting = 0
                while monotonic() < deadline:
                    with engines["runtime"].connect() as c:
                        waiting = c.scalar(
                            text(
                                "SELECT count(*) FROM pg_stat_activity WHERE "
                                "application_name=:label AND wait_event_type='Lock'"
                            ),
                            {"label": label},
                        )
                    if waiting == 2:
                        break
                    sleep(0.02)
                assert waiting == 2, "Both mutations must wait on the tenant mutex"
            assert sorted(f.result(timeout=5) for f in futures) == ["changed", "denied"]
        with tenant_transaction(engines["runtime"], bank.org) as c:
            assert (
                c.scalar(
                    text(
                        "SELECT count(*) FROM app.user_roles r JOIN app.users u "
                        "ON u.organization_id=r.organization_id AND u.id=r.user_id "
                        "WHERE r.role_code='organization_admin' AND u.status='active'"
                    )
                )
                == 1
            )
        assert sorted(event.outcome for event in journal(engines["runtime"], bank)) == [
            "denied",
            "succeeded",
        ]
        with race_engine.connect() as c:
            assert c.get_isolation_level() == "REPEATABLE READ"
    finally:
        race_engine.dispose()


def test_control_plane_lock_timeout_is_bounded_and_never_reports_success(engines, banks):
    bank = banks[0]
    held, release = Event(), Event()

    def hold():
        with tenant_transaction(engines["runtime"], bank.org) as c:
            c.execute(
                text("SELECT pg_advisory_xact_lock(CAST(:key AS bigint))"),
                {"key": lock_key(bank.org)},
            )
            held.set()
            release.wait(timeout=5)

    worker = Thread(target=hold)
    worker.start()
    assert held.wait(timeout=2)
    try:
        with pytest.raises(AccessControlError, match="^Access update failed$"):
            assign(engines["runtime"], bank, roles=("viewer",))
    finally:
        release.set()
        worker.join(timeout=2)
    assert not worker.is_alive() and version(engines["runtime"], bank) == 1
    assert not journal(engines["runtime"], bank)


def test_single_connection_pool_cleans_context_timeouts_and_denial_transaction(engines, banks):
    bank = banks[0]
    engine = create_engine(
        engines["runtime"].url, pool_size=1, max_overflow=0, pool_timeout=1, hide_parameters=True
    )
    try:
        with engine.connect() as c:
            before = c.execute(
                text(
                    "SELECT pg_backend_pid(),current_setting('lock_timeout'),"
                    "current_setting('statement_timeout')"
                )
            ).one()
        with pytest.raises(AccessDenied):
            replace_user_access(engine, command(engines["runtime"], bank, actor=bank.member))
        assign(engine, bank, roles=("viewer",), branch_ids=(bank.branches[0],))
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
            assert c.scalar(text("SELECT count(*) FROM app.user_roles")) == 0
    finally:
        engine.dispose()


def test_unknown_tenant_and_forged_commands_never_provision_or_grant(engines, banks):
    bank = banks[0]
    valid = command(engines["runtime"], bank, plan=AccessAssignment(roles=("viewer",)))
    with pytest.raises(AccessDenied):
        replace_user_access(
            engines["runtime"], valid.model_copy(update={"organization_id": uuid4()})
        )
    forged = valid.model_copy(update={"assignment": {"roles": ("platform_admin",)}})
    with pytest.raises(AccessControlError, match="^Access update failed$"):
        replace_user_access(engines["runtime"], forged)
    assert not journal(engines["runtime"], bank) and version(engines["runtime"], bank) == 1


@pytest.mark.parametrize("table", TABLES)
def test_database_primary_keys_reject_duplicate_grants(engines, banks, table):
    bank = banks[0]
    assign(
        engines["runtime"],
        bank,
        roles=("bank_analyst",),
        branch_ids=(bank.branches[0],),
        permissions=("customer_evidence:read",),
    )
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], bank.org) as c:
            c.execute(text(f"INSERT INTO app.{table} SELECT * FROM app.{table} LIMIT 1"))
    assert error.value.orig.sqlstate == "23505"


def test_a_role_in_another_tenant_cannot_be_borrowed(engines, banks):
    bank, foreign = banks
    with tenant_transaction(engines["migrator"], foreign.org) as c:
        c.execute(
            text("INSERT INTO app.roles(organization_id,code) VALUES(:org,'viewer')"),
            {"org": foreign.org},
        )
    with pytest.raises(DBAPIError) as error:
        with tenant_transaction(engines["runtime"], bank.org) as c:
            c.execute(
                text(
                    "INSERT INTO app.user_roles(organization_id,user_id,role_code) "
                    "VALUES(:org,:user,'viewer')"
                ),
                {"org": bank.org, "user": bank.member},
            )
    assert error.value.orig.sqlstate == "23503"


def test_mutation_overrides_autocommit_and_returns_pool_settings(engines, banks):
    bank = banks[0]
    unsafe_engine = create_engine(
        engines["runtime"].url, isolation_level="AUTOCOMMIT", hide_parameters=True
    )
    try:
        request = command(
            engines["runtime"],
            bank,
            plan=AccessAssignment(roles=("viewer",), branch_ids=(bank.branches[0],)),
        )
        replace_user_access(unsafe_engine, request)
        assert snapshot(engines["runtime"], bank).roles == frozenset({"viewer"})
        assert len(journal(engines["runtime"], bank)) == 1
        denied = command(
            engines["runtime"],
            bank,
            actor=bank.member,
            plan=AccessAssignment(roles=("organization_admin",)),
        )
        with pytest.raises(AccessDenied):
            replace_user_access(unsafe_engine, denied)
        assert len(journal(engines["runtime"], bank)) == 2
        assert journal(engines["runtime"], bank)[-1].outcome == "denied"
        with unsafe_engine.connect() as c:
            assert c.connection.driver_connection.autocommit
            assert c.scalar(text("SELECT count(*) FROM app.user_roles")) == 0
    finally:
        unsafe_engine.dispose()


def test_reader_never_observes_mixed_role_and_scope_commits(engines, banks):
    bank = banks[0]
    engine = engines["runtime"]
    assign(engine, bank, roles=("bank_analyst",), branch_ids=(bank.branches[0],))
    label = "rbac-view-" + uuid4().hex
    writer = create_engine(
        engine.url,
        hide_parameters=True,
        connect_args={"application_name": label, "connect_timeout": 5},
    )
    change = command(
        engine, bank, plan=AccessAssignment(roles=("viewer",), branch_ids=(bank.branches[1],))
    )
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            with tenant_transaction(engine, bank.org) as c:
                first = current_access(c, bank.org, bank.member)
                future = pool.submit(replace_user_access, writer, change)
                deadline = monotonic() + 2
                waiting = False
                while monotonic() < deadline:
                    with engine.connect() as observer:
                        waiting = observer.scalar(
                            text(
                                "SELECT EXISTS(SELECT 1 FROM pg_stat_activity "
                                "WHERE application_name=:label "
                                "AND wait_event_type='Lock')"
                            ),
                            {"label": label},
                        )
                    if waiting:
                        break
                    sleep(0.02)
                assert waiting and not future.done()
                assert current_access(c, bank.org, bank.member) == first
                assert first.allows("data:import", (bank.branches[0],))
                assert not first.allows("data:import", (bank.branches[1],))
            assert future.result(timeout=5).authorization_version == 3
        after = snapshot(engine, bank)
        assert after.roles == frozenset({"viewer"})
        assert after.branch_ids == frozenset({bank.branches[1]})
        assert not after.allows("data:import", after.branch_ids)
    finally:
        writer.dispose()


def test_reader_fails_closed_on_busy_or_stale_isolation(engines, banks):
    bank = banks[0]
    engine = engines["runtime"]
    with tenant_transaction(engine, bank.org) as writer:
        writer.execute(
            text("SELECT pg_advisory_xact_lock(CAST(:key AS bigint))"),
            {"key": lock_key(bank.org)},
        )
        with pytest.raises(AccessControlError, match="^Access check failed$"):
            with tenant_transaction(engine, bank.org) as reader:
                current_access(reader, bank.org, bank.admins[0])
    for isolation in ("REPEATABLE READ", "SERIALIZABLE"):
        with tenant_transaction(engine.execution_options(isolation_level=isolation), bank.org) as c:
            with pytest.raises(AccessDenied):
                current_access(c, bank.org, bank.admins[0])
