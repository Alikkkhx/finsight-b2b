"""Session lifecycle on real PostgreSQL, real crypto, races and journal faults."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from threading import Barrier, Event, Thread
from time import monotonic, sleep
from uuid import uuid4

import pytest
from app.db.tenant import tenant_transaction
from app.modules.auth.access.schemas import AccessAssignment, AccessChange
from app.modules.auth.access.service import replace_user_access
from app.modules.auth.bootstrap.schemas import BootstrapSpec
from app.modules.auth.bootstrap.service import bootstrap_organization
from app.modules.auth.sessions.errors import SessionDenied, SessionError
from app.modules.auth.sessions.models import AuthSession, RefreshToken
from app.modules.auth.sessions.repository import session_lock_key
from app.modules.auth.sessions.schemas import SessionSubject
from app.modules.auth.sessions.service import (
    authenticated_transaction,
    create_session,
    revoke_session,
    rotate_session,
)
from app.modules.auth.sessions.tokens import TokenCodec, new_refresh, refresh_digest
from pydantic import SecretBytes, SecretStr
from sqlalchemy import create_engine, insert, text
from sqlalchemy.exc import DBAPIError


@pytest.fixture
def codec():
    return TokenCodec(SecretBytes(bytes(range(32))))


@pytest.fixture
def bank(engines, bootstrapped):
    value = bootstrap_organization(
        engines["migrator"],
        BootstrapSpec(
            organization_slug="sessions-" + uuid4().hex,
            organization_name="Synthetic sessions bank",
            admin_email="admin@example.com",
        ),
        SecretStr("Synthetic sessions password"),
    )
    bootstrapped.append(value)
    return value


def start(engine, bank, codec, version=1):
    return create_session(
        engine,
        SessionSubject(
            organization_id=bank.organization_id,
            user_id=bank.admin_user_id,
            expected_authorization_version=version,
            request_id=uuid4(),
        ),
        codec,
    )


def rows(engine, bank):
    with tenant_transaction(engine, bank.organization_id) as c:
        return {
            "sessions": c.execute(text("SELECT * FROM app.auth_sessions ORDER BY id"))
            .mappings()
            .all(),
            "refresh": c.execute(text("SELECT * FROM app.refresh_tokens ORDER BY id"))
            .mappings()
            .all(),
            "audit": c.execute(
                text("SELECT action,outcome,metadata FROM app.audit_logs ORDER BY occurred_at,id")
            ).all(),
        }


def assert_denied(engine, pair, codec):
    with pytest.raises(SessionDenied, match="^Session denied$"):
        with authenticated_transaction(engine, pair.access_token, codec):
            pytest.fail("Denied credentials reached protected work")


def test_complete_real_session_state_hash_only_and_fresh_access(
    engines, bank, codec, capsys, caplog
):
    engine = engines["runtime"]
    pair = start(engine, bank, codec)
    data = rows(engine, bank)
    session, refresh = data["sessions"][0], data["refresh"][0]
    assert (session["id"], session["user_id"], session["authorization_version"]) == (
        pair.session_id,
        bank.admin_user_id,
        1,
    )
    assert (session["expires_at"] - session["created_at"]).total_seconds() == 7 * 86400
    assert session["revoked_at"] is session["revocation_reason"] is None
    assert refresh["secret_hash"] == refresh_digest(pair.refresh_token)
    assert refresh["consumed_at"] is None
    assert [item.action for item in data["audit"]] == ["user.create", "session.create"]
    with authenticated_transaction(engine, pair.access_token, codec) as ctx:
        assert ctx.session_id == pair.session_id
        assert ctx.access.organization_id == bank.organization_id
        assert ctx.access.user_id == bank.admin_user_id
        assert ctx.access.allows("users:manage")
        assert not ctx.access.allows("customer_evidence:read")
        assert ctx.connection.scalar(text("SELECT current_user")) == "finsight_runtime"
    output = capsys.readouterr()
    for credential in (pair.refresh_token, pair.access_token):
        assert (
            credential.get_secret_value()
            not in repr(pair) + repr(data) + output.out + output.err + caplog.text
        )


def test_rotation_retains_consumed_hash_and_absolute_expiry(engines, bank, codec):
    engine = engines["runtime"]
    first = start(engine, bank, codec)
    second = rotate_session(engine, first.refresh_token, codec)
    assert second.session_id == first.session_id and second.expires_at == first.expires_at
    assert second.refresh_token != first.refresh_token and second.access_token != first.access_token
    data = rows(engine, bank)
    assert len(data["sessions"]) == 1 and len(data["refresh"]) == 2
    history = {row["secret_hash"]: row for row in data["refresh"]}
    assert history[refresh_digest(first.refresh_token)]["consumed_at"] is not None
    assert history[refresh_digest(second.refresh_token)]["consumed_at"] is None
    for pair in (first, second):
        with authenticated_transaction(engine, pair.access_token, codec):
            pass
    assert [row.action for row in data["audit"]][-1] == "session.refresh"


@pytest.mark.parametrize("operation", ["rotate", "reuse", "logout", "inactive"])
def test_session_mutations_remain_atomic_when_database_clock_steps_back(
    engines, bank, codec, monkeypatch, operation
):
    engine = engines["runtime"]
    first = start(engine, bank, codec)
    if operation == "reuse":
        rotate_session(engine, first.refresh_token, codec)
    original = rows(engine, bank)
    before_creation = original["sessions"][0]["created_at"] - timedelta(seconds=1)
    monkeypatch.setattr("app.modules.auth.sessions.service._now", lambda c: before_creation)

    if operation == "rotate":
        successor = rotate_session(engine, first.refresh_token, codec)
        assert successor.expires_at == first.expires_at
        with authenticated_transaction(engine, successor.access_token, codec) as context:
            assert context.session_id == first.session_id
    elif operation == "logout":
        assert revoke_session(engine, first.refresh_token)
    else:
        if operation == "inactive":
            with tenant_transaction(engines["migrator"], bank.organization_id) as connection:
                connection.execute(text("UPDATE app.users SET status='inactive'"))
        with pytest.raises(SessionDenied):
            rotate_session(engine, first.refresh_token, codec)

    after = rows(engine, bank)
    session = after["sessions"][0]
    assert session["expires_at"] == original["sessions"][0]["expires_at"]
    for refresh in after["refresh"]:
        if refresh["consumed_at"] is not None:
            assert refresh["consumed_at"] >= refresh["created_at"]
    if operation != "rotate":
        assert session["revoked_at"] >= session["created_at"]
        assert (
            session["revocation_reason"]
            == {"logout": "logout", "reuse": "reuse", "inactive": "inactive"}[operation]
        )
        assert after["audit"][-1].action == (
            "session.reuse" if operation == "reuse" else "session.revoke"
        )
        assert_denied(engine, first, codec)


@pytest.mark.parametrize("operation", ["create", "rotate"])
def test_future_jwt_clock_fails_before_committing_a_session_pair(
    engines, bank, codec, monkeypatch, operation
):
    engine = engines["runtime"]
    first = start(engine, bank, codec)
    before = rows(engine, bank)
    ahead = datetime.now(UTC) + timedelta(seconds=60)
    monkeypatch.setattr("app.modules.auth.sessions.service._now", lambda c: ahead)
    with pytest.raises(SessionError) as error:
        if operation == "create":
            start(engine, bank, codec)
        else:
            rotate_session(engine, first.refresh_token, codec)
    assert type(error.value) is SessionError
    assert rows(engine, bank) == before
    with authenticated_transaction(engine, first.access_token, codec):
        pass


def test_reuse_commits_revocation_before_denial_and_kills_every_access(engines, bank, codec):
    engine = engines["runtime"]
    first = start(engine, bank, codec)
    second = rotate_session(engine, first.refresh_token, codec)
    with pytest.raises(SessionDenied):
        rotate_session(engine, first.refresh_token, codec)
    data = rows(engine, bank)
    assert data["sessions"][0]["revocation_reason"] == "reuse"
    assert data["sessions"][0]["revoked_at"] is not None
    assert [row.action for row in data["audit"]][-1] == "session.reuse"
    for pair in (first, second):
        assert_denied(engine, pair, codec)
    with pytest.raises(SessionDenied):
        rotate_session(engine, second.refresh_token, codec)


def test_fake_secret_cannot_revoke_even_with_real_consumed_token_id(engines, bank, codec):
    engine = engines["runtime"]
    first = start(engine, bank, codec)
    second = rotate_session(engine, first.refresh_token, codec)
    pieces = first.refresh_token.get_secret_value().split(".")
    pieces[-1] = (
        new_refresh(bank.organization_id, first.session_id).get_secret_value().split(".")[-1]
    )
    forged = SecretStr(".".join(pieces))
    before = rows(engine, bank)
    for action in (
        lambda: rotate_session(engine, forged, codec),
        lambda: revoke_session(engine, forged),
    ):
        with pytest.raises(SessionDenied):
            action()
    assert rows(engine, bank) == before
    with authenticated_transaction(engine, second.access_token, codec):
        pass


def test_logout_is_idempotent_and_does_not_need_current_access_jwt(engines, bank, codec):
    engine = engines["runtime"]
    pair = start(engine, bank, codec)
    assert revoke_session(engine, pair.refresh_token)
    before = rows(engine, bank)
    assert not revoke_session(engine, pair.refresh_token)
    assert rows(engine, bank) == before
    assert before["sessions"][0]["revocation_reason"] == "logout"
    assert_denied(engine, pair, codec)


@pytest.mark.parametrize("state", ["user", "organization", "version"])
def test_current_database_state_overrides_unexpired_signed_jwt(engines, bank, codec, state):
    engine = engines["runtime"]
    pair = start(engine, bank, codec)
    with tenant_transaction(engines["migrator"], bank.organization_id) as c:
        if state == "organization":
            c.execute(text("UPDATE app.organizations SET status='inactive'"))
        elif state == "user":
            c.execute(text("UPDATE app.users SET status='inactive'"))
        else:
            c.execute(text("UPDATE app.users SET authorization_version=authorization_version+1"))
    assert_denied(engine, pair, codec)
    with pytest.raises(SessionDenied):
        rotate_session(engine, pair.refresh_token, codec)
    session = rows(engine, bank)["sessions"][0]
    assert session["revoked_at"] is not None
    assert session["revocation_reason"] == (
        "authorization_changed" if state == "version" else "inactive"
    )


def test_real_access_service_revocation_invalidates_old_version(engines, bank, codec):
    engine = engines["runtime"]
    pair = start(engine, bank, codec)
    replace_user_access(
        engine,
        AccessChange(
            organization_id=bank.organization_id,
            actor_id=bank.admin_user_id,
            target_user_id=bank.admin_user_id,
            expected_authorization_version=1,
            request_id=uuid4(),
            assignment=AccessAssignment(
                roles=("organization_admin",), permissions=("customer_evidence:read",)
            ),
        ),
    )
    assert_denied(engine, pair, codec)
    with pytest.raises(SessionDenied):
        start(engine, bank, codec, version=1)
    new = start(engine, bank, codec, version=2)
    with authenticated_transaction(engine, new.access_token, codec) as ctx:
        assert ctx.access.authorization_version == 2


def test_expired_family_blocks_access_and_refresh_without_extending(engines, bank, codec):
    engine = engines["runtime"]
    pair = start(engine, bank, codec)
    with tenant_transaction(engines["migrator"], bank.organization_id) as c:
        c.execute(
            text(
                "UPDATE app.auth_sessions SET created_at=clock_timestamp()-interval '8 days', "
                "expires_at=clock_timestamp()-interval '2 days' WHERE id=:id"
            ),
            {"id": pair.session_id},
        )
    assert_denied(engine, pair, codec)
    before = rows(engine, bank)["refresh"]
    with pytest.raises(SessionDenied):
        rotate_session(engine, pair.refresh_token, codec)
    assert rows(engine, bank)["refresh"] == before
    assert revoke_session(engine, pair.refresh_token)


def test_signed_foreign_binding_cannot_select_another_tenants_session(engines, bank, codec):
    engine = engines["runtime"]
    pair = start(engine, bank, codec)
    now = datetime.now(UTC)
    for org, user in ((uuid4(), bank.admin_user_id), (bank.organization_id, uuid4())):
        forged = codec.issue_access(org, user, pair.session_id, 1, now, now + timedelta(days=7))
        with pytest.raises(SessionDenied):
            with authenticated_transaction(engine, forged, codec):
                pytest.fail("Foreign binding was authenticated")
    pieces = pair.refresh_token.get_secret_value().split(".")
    pieces[1] = uuid4().hex
    with pytest.raises(SessionDenied):
        rotate_session(engine, SecretStr(".".join(pieces)), codec)
    assert rows(engine, bank)["sessions"][0]["revoked_at"] is None


@pytest.mark.parametrize("role", ["runtime", "migrator"])
def test_real_rls_without_context_or_foreign_context(engines, bank, codec, role):
    start(engines["runtime"], bank, codec)
    for table in ("auth_sessions", "refresh_tokens"):
        with engines[role].connect() as c:
            assert c.scalar(text(f"SELECT count(*) FROM app.{table}")) == 0
        with tenant_transaction(engines[role], uuid4()) as c:
            assert c.scalar(text(f"SELECT count(*) FROM app.{table}")) == 0
            statement = text(
                f"UPDATE app.{table} SET organization_id=:other WHERE organization_id=:org"
            )
            values = {"other": uuid4(), "org": bank.organization_id}
            if role == "runtime":
                with pytest.raises(DBAPIError) as error:
                    c.execute(statement, values)
                assert error.value.orig.sqlstate == "42501"
            else:
                assert c.execute(statement, values).rowcount == 0


@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM app.auth_sessions",
        "DELETE FROM app.refresh_tokens",
        "UPDATE app.auth_sessions SET expires_at=clock_timestamp()",
        "UPDATE app.auth_sessions SET authorization_version=2",
        "UPDATE app.refresh_tokens SET secret_hash=repeat('0',64)",
        "TRUNCATE app.auth_sessions",
    ],
)
def test_runtime_cannot_delete_or_rewrite_session_identity(engines, bank, codec, statement):
    start(engines["runtime"], bank, codec)
    with tenant_transaction(engines["runtime"], bank.organization_id) as c:
        with pytest.raises(DBAPIError) as error:
            c.execute(text(statement))
        assert error.value.orig.sqlstate == "42501"


@pytest.mark.parametrize(
    "update",
    [
        "revoked_at=clock_timestamp()",
        "revocation_reason='logout'",
        "revoked_at=clock_timestamp(),revocation_reason='invalid'",
        "expires_at=created_at",
        "expires_at=created_at+interval '8 days'",
        "authorization_version=0",
    ],
)
def test_database_rejects_invalid_state_even_for_owner(engines, bank, codec, update):
    start(engines["runtime"], bank, codec)
    with tenant_transaction(engines["migrator"], bank.organization_id) as c:
        with pytest.raises(DBAPIError) as error:
            c.execute(text("UPDATE app.auth_sessions SET " + update))
        assert error.value.orig.sqlstate == "23514"


def test_concurrent_refresh_commits_single_success_then_revokes_family(engines, bank, codec):
    engine = engines["runtime"]
    pair = start(engine, bank, codec)
    barrier = Barrier(2)

    def run():
        barrier.wait(timeout=5)
        try:
            return rotate_session(engine, pair.refresh_token, codec)
        except SessionDenied:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: run(), range(2)))
    winners = [item for item in outcomes if item is not None]
    assert len(winners) == 1
    assert len(rows(engine, bank)["refresh"]) == 2
    assert rows(engine, bank)["sessions"][0]["revocation_reason"] == "reuse"
    assert_denied(engine, winners[0], codec)


def test_authenticated_reader_blocks_logout_until_its_transaction_finishes(engines, bank, codec):
    engine = engines["runtime"]
    pair = start(engine, bank, codec)
    started = Event()

    def logout():
        started.set()
        return revoke_session(engine, pair.refresh_token)

    with ThreadPoolExecutor(max_workers=1) as pool:
        with authenticated_transaction(engine, pair.access_token, codec) as ctx:
            future = pool.submit(logout)
            assert started.wait(timeout=2)
            deadline = monotonic() + 2
            waiting = False
            while monotonic() < deadline:
                with engine.connect() as observer:
                    waiting = observer.scalar(
                        text(
                            "SELECT EXISTS(SELECT 1 FROM pg_locks "
                            "WHERE locktype='advisory' AND NOT granted)"
                        )
                    )
                if waiting:
                    break
                sleep(0.02)
            assert waiting and not future.done()
            assert (
                ctx.connection.scalar(
                    text("SELECT revoked_at FROM app.auth_sessions WHERE id=:id"),
                    {"id": pair.session_id},
                )
                is None
            )
        assert future.result(timeout=5)
    assert_denied(engine, pair, codec)


def test_busy_reader_fails_closed_and_mutator_wait_is_bounded(engines, bank, codec):
    engine = engines["runtime"]
    pair = start(engine, bank, codec)
    held, release = Event(), Event()

    def hold():
        with tenant_transaction(engine, bank.organization_id) as c:
            c.execute(
                text("SELECT pg_advisory_xact_lock(CAST(:key AS bigint))"),
                {"key": session_lock_key(pair.session_id)},
            )
            held.set()
            release.wait(timeout=6)

    thread = Thread(target=hold)
    thread.start()
    assert held.wait(timeout=2)
    try:
        with pytest.raises(SessionError):
            with authenticated_transaction(engine, pair.access_token, codec):
                pytest.fail("Busy session was accepted")
        with pytest.raises(SessionError):
            rotate_session(engine, pair.refresh_token, codec)
    finally:
        release.set()
        thread.join(timeout=2)
    assert not thread.is_alive()
    assert len(rows(engine, bank)["refresh"]) == 1


@contextmanager
def audit_fault(engine, bank, action):
    name = "session_fault_" + uuid4().hex
    # All interpolated SQL values are fixed catalog actions or generated UUID/identifiers.
    assert action in ("session.create", "session.refresh", "session.revoke", "session.reuse")
    with engine.begin() as c:
        c.execute(
            text(
                f"CREATE FUNCTION app.{name}() RETURNS trigger LANGUAGE plpgsql AS $$ "
                f"BEGIN IF NEW.organization_id='{bank.organization_id}'::uuid "
                f"AND NEW.action='{action}' THEN RAISE EXCEPTION 'Synthetic session audit outage'; "
                "END IF; RETURN NEW; END $$"
            )
        )
        c.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE INSERT ON app.audit_logs "
                f"FOR EACH ROW EXECUTE FUNCTION app.{name}()"
            )
        )
    try:
        yield
    finally:
        with engine.begin() as c:
            c.execute(text(f"DROP TRIGGER {name} ON app.audit_logs"))
            c.execute(text(f"DROP FUNCTION app.{name}()"))


@pytest.mark.parametrize(
    "action", ["session.create", "session.refresh", "session.revoke", "session.reuse"]
)
def test_real_audit_failure_rolls_back_all_security_mutations(engines, bank, codec, action):
    engine = engines["runtime"]
    pair = None if action == "session.create" else start(engine, bank, codec)
    if action == "session.reuse":
        rotate_session(engine, pair.refresh_token, codec)
    before = rows(engine, bank)
    with audit_fault(engines["migrator"], bank, action):
        with pytest.raises(SessionError, match="^Session operation failed$"):
            if action == "session.create":
                start(engine, bank, codec)
            elif action == "session.revoke":
                revoke_session(engine, pair.refresh_token)
            else:
                rotate_session(engine, pair.refresh_token, codec)
    assert rows(engine, bank) == before
    if action == "session.reuse":
        with pytest.raises(SessionDenied):
            rotate_session(engine, pair.refresh_token, codec)
        assert rows(engine, bank)["sessions"][0]["revocation_reason"] == "reuse"


@pytest.mark.parametrize("isolation", ["AUTOCOMMIT", "REPEATABLE READ"])
def test_normalized_transaction_restores_pool_context_and_locks(engines, bank, codec, isolation):
    engine = create_engine(
        engines["runtime"].url,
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
        pair = start(engine, bank, codec)
        pair = rotate_session(engine, pair.refresh_token, codec)
        with authenticated_transaction(engine, pair.access_token, codec):
            pass
        revoke_session(engine, pair.refresh_token)
        assert_denied(engine, pair, codec)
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
            assert not c.scalar(text("SELECT count(*) FROM app.auth_sessions"))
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


@pytest.mark.parametrize("error_type", [ValueError, TypeError, SessionDenied])
def test_caller_errors_are_not_reclassified_or_audited_as_auth_failure(
    engines, bank, codec, error_type
):
    engine = engines["runtime"]
    pair = start(engine, bank, codec)
    before = rows(engine, bank)
    with pytest.raises(error_type):
        with authenticated_transaction(engine, pair.access_token, codec):
            raise error_type()
    assert rows(engine, bank) == before


@pytest.mark.parametrize("role", ["runtime", "migrator"])
@pytest.mark.parametrize("model", [AuthSession, RefreshToken])
def test_with_check_rejects_cross_tenant_insert_without_application_filter(
    engines, bank, codec, role, model
):
    start(engines["runtime"], bank, codec)
    data = rows(engines["migrator"], bank)
    values = dict(data["sessions" if model is AuthSession else "refresh"][0])
    values["id"] = uuid4()
    with tenant_transaction(engines[role], uuid4()) as c:
        with pytest.raises(DBAPIError) as error:
            c.execute(insert(model).values(**values))
        assert error.value.orig.sqlstate == "42501"


@pytest.mark.parametrize("model", [AuthSession, RefreshToken])
def test_composite_fk_rejects_foreign_user_or_session(engines, bank, bootstrapped, codec, model):
    first = start(engines["runtime"], bank, codec)
    other = bootstrap_organization(
        engines["migrator"],
        BootstrapSpec(
            organization_slug="sessions-fk-" + uuid4().hex,
            organization_name="Synthetic other tenant",
            admin_email="other@example.com",
        ),
        SecretStr("Synthetic other password"),
    )
    bootstrapped.append(other)
    data = rows(engines["migrator"], bank)
    values = dict(data["sessions" if model is AuthSession else "refresh"][0])
    values.update(id=uuid4(), organization_id=other.organization_id)
    if model is RefreshToken:
        values["secret_hash"] = refresh_digest(new_refresh(other.organization_id, first.session_id))
    with tenant_transaction(engines["migrator"], other.organization_id) as c:
        with pytest.raises(DBAPIError) as error:
            c.execute(insert(model).values(**values))
        assert error.value.orig.sqlstate == "23503"
