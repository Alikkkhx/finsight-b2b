"""Publication against real PostgreSQL/S3: commit, rollback, races and current access."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from datetime import date
from io import BytesIO
from pathlib import Path
from threading import Barrier, Event
from time import monotonic
from uuid import UUID, uuid4

import pytest
from alembic import command as migrations
from alembic.config import Config
from app.db.tenant import tenant_transaction
from app.modules.datasets.dataset_source import DatasetSourceError
from app.storage.adapter import ObjectKey
from dataset_mapping_http import DIRECT_ORIGIN
from dataset_mapping_http import direct_clients as direct_clients
from dataset_upload_http import (
    add_staff,
    assert_error,
    audit_fault,
    audit_for_requests,
    login,
    rows,
)
from dataset_upload_http import live_upload as live_upload
from release_validation_http import control_for, draft, release_inputs
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError


def validated(client, headers, owner, bank, *, inputs=None, control=None):
    if inputs is None:
        inputs, _ = release_inputs(client, headers, bank)
    release_id = draft(client, headers, inputs)
    if control is None:
        control = control_for(owner, bank)
    result = client.post(
        f"/api/v1/data-releases/{release_id}/validate",
        headers=headers,
        json={"control_id": str(control.control_id)},
    )
    assert result.status_code == 200 and result.json()["state"] == "validated"
    return release_id, result.json()


def publish(client, headers, release_id, parent=None, key=None):
    return client.post(
        f"/api/v1/data-releases/{release_id}/publish",
        headers=headers | {"Idempotency-Key": key or str(uuid4())},
        json={"parent_release_id": parent},
    )


def head(bank):
    return f"/api/v1/branches/{bank.branch}/data-release"


def receipt(release_id):
    return f"/api/v1/data-releases/{release_id}/publication"


def test_publication_atomic_activation_history_and_replays(live_upload, direct_clients):
    owner, _, origin, bank, edge = live_upload
    own = bank()
    client = direct_clients()
    headers = login(client, DIRECT_ORIGIN, own)
    first, report = validated(client, headers, owner, own)
    key = str(uuid4())
    assert_error(client.get(head(own)), 404, "NOT_FOUND")
    with audit_fault(owner, own, action="release.publish"):
        assert_error(publish(client, headers, first, key=key), 503, "RELEASE_UNAVAILABLE")
    assert rows(owner, own, "release_publications") == []
    assert rows(owner, own, "branch_release_heads") == []
    assert client.get(f"/api/v1/data-releases/{first}").json()["state"] == "draft"
    published = publish(client, headers, first, key=key)
    assert published.status_code == 201
    first_receipt = published.json()
    assert first_receipt["state"] == first_receipt["release"]["state"] == "published"
    assert first_receipt["validation_id"] == report["validation_id"]
    assert first_receipt["manifest_hash"] == report["input_checksum"]
    assert first_receipt["parent_release_id"] is None
    assert published.headers["location"] == receipt(first)
    assert published.headers["cache-control"] == "no-store"
    assert client.get(head(own)).json() == client.get(receipt(first)).json() == first_receipt
    assert client.get(f"/api/v1/data-releases/{first}").json()["state"] == "published"
    # Historical validation and its checksum are not rewritten by publication.
    assert client.get(f"/api/v1/data-releases/{first}/validation").json() == report
    second, _ = validated(client, headers, owner, own)
    assert_error(publish(client, headers, second), 409, "RELEASE_PARENT_CONFLICT")
    with audit_fault(owner, own, action="release.publish"):
        assert_error(publish(client, headers, second, first), 503, "RELEASE_UNAVAILABLE")
    assert client.get(head(own)).json() == first_receipt
    browser = edge()
    browser_headers = login(browser, origin, own)
    second_result = publish(browser, browser_headers, second, first)
    assert second_result.status_code == 201
    assert second_result.json()["parent_release_id"] == first
    assert client.get(head(own)).json() == second_result.json()
    assert client.get(receipt(first)).json() == first_receipt
    # An old successful request never reactivates its historical release.
    assert publish(client, headers, first, key=key).json() == first_receipt
    assert client.get(head(own)).json() == second_result.json()
    assert_error(publish(client, headers, first, second, key), 409, "IDEMPOTENCY_CONFLICT")
    assert_error(publish(client, headers, first), 409, "RELEASE_ALREADY_PUBLISHED")
    assert_error(publish(client, headers, second, first, key), 409, "IDEMPOTENCY_CONFLICT")
    events = audit_for_requests(owner, own, (UUID(published.headers["x-request-id"]),))
    assert len(events) == 1 and events[0]["action"] == "release.publish"
    assert browser.get(head(own)).json() == second_result.json()
    assert browser.get(receipt(first)).json() == first_receipt
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    with pytest.raises(DBAPIError) as protected:
        migrations.downgrade(config, "0018")
    assert protected.value.orig.sqlstate == "55000"
    with owner.connect() as connection:
        assert (
            connection.scalar(text("SELECT version_num FROM migration.alembic_version")) == "0019"
        )
    for private in (
        "A-001",
        "L-001",
        "SYNTHETIC-PRIVATE-ROW",
        "storage_key",
        "idempotency_key_hash",
    ):
        assert private not in published.text


def test_publication_serializes_duplicate_and_competing_requests(live_upload, direct_clients):
    owner, _, _, bank, _ = live_upload
    own = bank()
    clients = [direct_clients(), direct_clients()]
    headers = [login(client, DIRECT_ORIGIN, own) for client in clients]
    base, _ = validated(clients[0], headers[0], owner, own)
    key = str(uuid4())

    def race(releases, keys, parent):
        barrier = Barrier(2)

        def run(index):
            barrier.wait(timeout=15)
            return publish(clients[index], headers[index], releases[index], parent, keys[index])

        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(run, range(2)))

    responses = race([base, base], [key, key], None)
    assert [r.status_code for r in responses] == [201, 201]
    assert responses[0].json() == responses[1].json()
    assert len(rows(owner, own, "release_publications")) == 1
    events = audit_for_requests(
        owner, own, tuple(UUID(r.headers["x-request-id"]) for r in responses)
    )
    assert len(events) == 1 and events[0]["action"] == "release.publish"
    inputs, _ = release_inputs(clients[0], headers[0], own)
    control = control_for(owner, own)
    candidates = [
        validated(clients[0], headers[0], owner, own, inputs=inputs, control=control)[0]
        for _ in range(2)
    ]
    responses = race(candidates, [str(uuid4()), str(uuid4())], base)
    assert sorted(r.status_code for r in responses) == [201, 409]
    winner = next(r for r in responses if r.status_code == 201).json()
    assert_error(next(r for r in responses if r.status_code == 409), 409, "RELEASE_PARENT_CONFLICT")
    assert clients[0].get(head(own)).json() == winner
    assert len(rows(owner, own, "release_publications")) == 2


def test_publication_requires_validation_and_checks_original_again(live_upload, direct_clients):
    owner, store, _, bank, _ = live_upload
    own = bank()
    client = direct_clients()
    headers = login(client, DIRECT_ORIGIN, own)
    inputs, _ = release_inputs(client, headers, own)
    release_id = draft(client, headers, inputs)
    assert_error(publish(client, headers, release_id), 409, "RELEASE_NOT_VALIDATED")
    result = client.post(f"/api/v1/data-releases/{release_id}/validate", headers=headers, json={})
    assert result.status_code == 200 and result.json()["state"] == "rejected"
    assert_error(publish(client, headers, release_id), 409, "RELEASE_NOT_VALIDATED")
    good, report = validated(client, headers, owner, own, inputs=inputs)
    actor = client.get(f"/api/v1/data-releases/{release_id}").json()["created_by"]
    runtime = client.app.state.auth_resources.engine
    with pytest.raises(DBAPIError) as gate, tenant_transaction(runtime, own.id) as connection:
        connection.execute(
            text(
                "INSERT INTO app.release_publications(organization_id,branch_id,release_id,"
                "published_by,manifest_hash,idempotency_key_hash,request_hash) "
                "VALUES(:org,:branch,:id,:actor,:hash,:hash,:hash)"
            ),
            {
                "org": own.id,
                "branch": own.branch,
                "id": UUID(release_id),
                "actor": UUID(actor),
                "hash": "0" * 64,
            },
        )
    assert gate.value.orig.sqlstate == "23514"
    source = next(
        r
        for r in rows(owner, own, "dataset_versions")
        if str(r["id"]) == inputs["loans"]["dataset_version_id"]
    )
    object_key = ObjectKey(source["storage_key"])
    store.delete(object_key)
    assert_error(publish(client, headers, good), 503, "SOURCE_UNAVAILABLE")
    store.put(
        object_key, BytesIO(b"loan_key,application_key\nL-001,A-002\n"), content_type="text/csv"
    )
    assert_error(publish(client, headers, good), 409, "RELEASE_SOURCE_CHANGED")
    assert client.get(f"/api/v1/data-releases/{good}/validation").json() == report
    assert rows(owner, own, "release_publications") == []
    assert rows(owner, own, "branch_release_heads") == []


def test_publication_scope_csrf_and_direct_database_boundaries(live_upload, direct_clients):
    owner, _, _, bank, _ = live_upload
    own, foreign = bank(), bank()
    admin, outsider, viewer, hidden = (direct_clients() for _ in range(4))
    headers = login(admin, DIRECT_ORIGIN, own)
    foreign_headers = login(outsider, DIRECT_ORIGIN, foreign)
    viewer_email, _ = add_staff(admin, headers, own, "viewer")
    viewer_headers = login(viewer, DIRECT_ORIGIN, own, email=viewer_email)
    other_branch = uuid4()
    with tenant_transaction(owner, own.id) as connection:
        connection.execute(
            text(
                "INSERT INTO app.branches(id,organization_id,branch_code,name) "
                "VALUES(:id,:org,'18','Synthetic hidden branch')"
            ),
            {"id": other_branch, "org": own.id},
        )
    hidden_email, _ = add_staff(admin, headers, replace(own, branch=other_branch), "bank_analyst")
    hidden_headers = login(hidden, DIRECT_ORIGIN, own, email=hidden_email)
    release_id, _ = validated(admin, headers, owner, own)
    assert_error(publish(outsider, foreign_headers, release_id), 404, "NOT_FOUND")
    assert_error(publish(viewer, viewer_headers, release_id), 403, "FORBIDDEN")
    assert_error(publish(hidden, hidden_headers, release_id), 404, "NOT_FOUND")
    assert_error(
        admin.post(
            f"/api/v1/data-releases/{release_id}/publish",
            headers={"Idempotency-Key": str(uuid4())},
            json={"parent_release_id": None},
        ),
        403,
        "FORBIDDEN",
    )
    assert publish(admin, headers, release_id).status_code == 201
    for path in (receipt(release_id), head(own)):
        assert_error(outsider.get(path), 404, "NOT_FOUND")
        assert_error(hidden.get(path), 404, "NOT_FOUND")
        assert_error(viewer.get(path), 403, "FORBIDDEN")
    runtime = admin.app.state.auth_resources.engine
    for table in ("release_publications", "branch_release_heads"):
        statement = text(f"SELECT release_id FROM app.{table}")
        with runtime.connect() as connection:
            assert connection.execute(statement).all() == []
        with tenant_transaction(runtime, foreign.id) as connection:
            assert connection.execute(statement).all() == []
        with tenant_transaction(runtime, own.id) as connection:
            assert connection.scalar(statement) == UUID(release_id)
    with pytest.raises(DBAPIError) as immutable, tenant_transaction(runtime, own.id) as connection:
        connection.execute(
            text("UPDATE app.release_publications SET manifest_hash=:hash"), {"hash": "0" * 64}
        )
    assert immutable.value.orig.sqlstate == "42501"
    with pytest.raises(DBAPIError) as chain, tenant_transaction(runtime, own.id) as connection:
        connection.execute(text("UPDATE app.branch_release_heads SET release_id=release_id"))
    assert chain.value.orig.sqlstate == "23514"
    # Cross-scope insertion cannot bypass tenant RLS or the scoped validation gate.
    with pytest.raises(DBAPIError), tenant_transaction(runtime, foreign.id) as connection:
        connection.execute(
            text(
                "INSERT INTO app.branch_release_heads(organization_id,branch_id,release_id) "
                "VALUES(:org,:branch,:id)"
            ),
            {"org": own.id, "branch": own.branch, "id": UUID(release_id)},
        )


def test_publication_reauthorizes_after_source_read(live_upload, direct_clients, monkeypatch):
    owner, _, _, bank, _ = live_upload
    own = bank()
    client = direct_clients()
    headers = login(client, DIRECT_ORIGIN, own)
    release_id, _ = validated(client, headers, owner, own)
    store = client.app.state.health_resources.storage
    original = store.get
    changed = []

    def revoke_then_read(key, destination, *, deadline=None):
        if not changed:
            with tenant_transaction(owner, own.id) as connection:
                connection.execute(
                    text("UPDATE app.users SET status='inactive' WHERE organization_id=:org"),
                    {"org": own.id},
                )
            changed.append(True)
        return original(key, destination, deadline=deadline)

    monkeypatch.setattr(store, "get", revoke_then_read)
    assert_error(publish(client, headers, release_id), 401, "UNAUTHENTICATED")
    assert rows(owner, own, "release_publications") == []
    assert rows(owner, own, "branch_release_heads") == []


def test_publication_rejects_coverage_regression_and_inactive_branch(live_upload, direct_clients):
    owner, _, _, bank, _ = live_upload
    own = bank()
    client = direct_clients()
    headers = login(client, DIRECT_ORIGIN, own)
    inputs, _ = release_inputs(client, headers, own)
    first, _ = validated(client, headers, owner, own, inputs=inputs)
    assert publish(client, headers, first).status_code == 201
    short = inputs | {"as_of": "2026-10-20"}
    control = control_for(owner, own, as_of=date(2026, 10, 20))
    second, _ = validated(client, headers, owner, own, inputs=short, control=control)
    assert_error(publish(client, headers, second, first), 409, "RELEASE_COVERAGE_REGRESSION")
    third, _ = validated(client, headers, owner, own, inputs=inputs)
    with tenant_transaction(owner, own.id) as connection:
        connection.execute(
            text("UPDATE app.branches SET status='inactive' WHERE id=:id"), {"id": own.branch}
        )
    assert_error(publish(client, headers, third, first), 409, "RELEASE_BRANCH_INACTIVE")
    assert len(rows(owner, own, "release_publications")) == 1


def test_publication_busy_slot_provides_retry_after(live_upload, direct_clients):
    owner, _, _, bank, _ = live_upload
    own = bank()
    client = direct_clients()
    headers = login(client, DIRECT_ORIGIN, own)
    release_id, _ = validated(client, headers, owner, own)
    slots = client.app.state.dataset_file_slots
    assert slots.acquire(blocking=False)
    try:
        response = publish(client, headers, release_id)
    finally:
        slots.release()
    assert_error(response, 429, "RATE_LIMITED")
    assert response.headers.get("retry-after") == "1"
    assert rows(owner, own, "release_publications") == []


def test_matching_retry_cannot_race_between_initial_lookup_and_preconditions(
    live_upload, direct_clients, monkeypatch
):
    from app.modules.datasets import publication_service as service

    owner, _, _, bank, _ = live_upload
    own = bank()
    first, second = direct_clients(), direct_clients()
    first_headers = login(first, DIRECT_ORIGIN, own)
    second_headers = login(second, DIRECT_ORIGIN, own)
    release_id, _ = validated(first, first_headers, owner, own)
    key = str(uuid4())
    first_engine = first.app.state.auth_resources.engine
    second_engine = second.app.state.auth_resources.engine
    paused, release_first, second_started = Event(), Event(), Event()
    second_pid = []
    replay = service._replay
    transaction = service.release_request

    @contextmanager
    def observe_transaction(*args):
        with transaction(*args) as context:
            if context.connection.engine.pool is second_engine.pool:
                second_pid.append(context.connection.scalar(text("SELECT pg_backend_pid()")))
                second_started.set()
            yield context

    def pause_first_lookup(context, *args):
        result = replay(context, *args)
        if context.connection.engine.pool is first_engine.pool and not paused.is_set():
            assert result is None
            paused.set()
            assert release_first.wait(timeout=20)
        return result

    monkeypatch.setattr(service, "release_request", observe_transaction)
    monkeypatch.setattr(service, "_replay", pause_first_lookup)
    with ThreadPoolExecutor(max_workers=2) as pool:
        initial = pool.submit(publish, first, first_headers, release_id, None, key)
        try:
            assert paused.wait(timeout=15)
            duplicate = pool.submit(publish, second, second_headers, release_id, None, key)
            assert second_started.wait(timeout=15)
            # Before the fix, the duplicate commits in this window. With the fix,
            # PG shows it waiting on the key lock. Neither outcome relies on timing.
            deadline = monotonic() + 10
            while not duplicate.done():
                with first_engine.connect() as connection:
                    wait = connection.execute(
                        text(
                            "SELECT wait_event_type,wait_event FROM pg_stat_activity WHERE pid=:pid"
                        ),
                        {"pid": second_pid[0]},
                    ).one_or_none()
                if wait == ("Lock", "advisory"):
                    break
                assert monotonic() < deadline, "Duplicate neither completed nor reached key lock"
                Event().wait(0.02)
        finally:
            release_first.set()
        results = [initial.result(timeout=20), duplicate.result(timeout=20)]
    assert [r.status_code for r in results] == [201, 201]
    assert results[0].json() == results[1].json()
    assert len(rows(owner, own, "release_publications")) == 1


def test_matching_retry_recovers_committed_receipt_after_source_failure(
    live_upload, direct_clients, monkeypatch
):
    owner, _, _, bank, _ = live_upload
    own = bank()
    first, second = direct_clients(), direct_clients()
    headers = login(first, DIRECT_ORIGIN, own)
    other_headers = login(second, DIRECT_ORIGIN, own)
    release_id, _ = validated(first, headers, owner, own)
    key = str(uuid4())
    completed = []

    def commit_duplicate_then_fail(key_to_read, destination, *, deadline=None):
        result = publish(second, other_headers, release_id, key=key)
        assert result.status_code == 201
        completed.append(result.json())
        raise DatasetSourceError(503, "SOURCE_UNAVAILABLE", "Source is unavailable.")

    monkeypatch.setattr(first.app.state.health_resources.storage, "get", commit_duplicate_then_fail)
    result = publish(first, headers, release_id, key=key)
    assert result.status_code == 201
    assert completed == [result.json()]
    assert len(rows(owner, own, "release_publications")) == 1
    assert first.get(head(own)).json() == result.json()
