"""CSV jobs delivered by the real dispatcher, Redis and Linux worker."""

import json
from hashlib import sha256
from io import BytesIO
from time import monotonic, sleep
from uuid import UUID, uuid4

import pytest
from app.db.tenant import tenant_transaction
from app.modules.auth.access.schemas import AccessAssignment
from app.modules.auth.staff import change_staff_access, create_staff
from app.modules.jobs.enqueue import enqueue_parse_job
from app.storage.adapter import ObjectKey
from app.workers.application import PARSE_TASK, QUEUE, create_celery
from app.workers.probe import await_probe, submit_probe
from dataset_mapping_http import DIRECT_ORIGIN
from dataset_mapping_http import direct_clients as direct_clients
from dataset_upload_http import CSV as TEST_CSV
from dataset_upload_http import (
    assert_error,
    audit_for_requests,
    login,
    rows,
    successful_upload,
    upload,
)
from dataset_upload_http import live_upload as live_upload
from jobs_http import (
    CSV,
    PRIVATE_SOURCE_VALUE,
    assert_status,
    enqueue,
    enqueue_with_lost_publication,
    job_rows,
    parse_request,
    signed_transaction,
    status_path,
    upload_original,
)
from jobs_http import runtime as runtime
from pydantic import SecretStr
from sqlalchemy import text


def current_job(owner, bank, command):
    (job,) = job_rows(owner, bank, "jobs", command.job_id)
    assert job["id"] == command.job_id
    return job


def wait_for_terminal(owner, bank, command):
    # Include one durable re-publication window plus the bounded file operation.
    deadline = monotonic() + 55
    while monotonic() < deadline:
        job = current_job(owner, bank, command)
        if job["state"] in ("succeeded", "failed", "cancelled"):
            return job
        sleep(0.2)
    pytest.fail(f"CSV job did not reach a terminal state (last state: {job['state']})")


def attempts_for(owner, bank, command):
    return sorted(
        job_rows(owner, bank, "job_attempts", command.job_id), key=lambda row: row["ordinal"]
    )


def check_status(browser, command, job, attempts):
    safe_fields = ("ordinal", "state", "started_at", "finished_at", "error_code")
    assert_status(
        browser.get(status_path(command)),
        job,
        [{field: row[field] for field in safe_fields} for row in attempts],
    )


def wake_route(owner, bank, command, *, expire_attempt=False):
    # Only shorten elapsed time for this fixture. The dispatcher and worker still
    # perform all recovery and state transitions through the production functions.
    params = {"org": bank.id, "job": command.job_id}
    with tenant_transaction(owner, bank.id) as connection:
        if expire_attempt:
            attempt = connection.execute(
                text(
                    "UPDATE app.job_attempts "
                    "SET started_at=clock_timestamp()-interval '46 seconds' "
                    "WHERE organization_id=:org AND job_id=:job AND state='running'"
                ),
                params,
            )
            assert attempt.rowcount == 1
        route = connection.execute(
            text(
                "UPDATE app.job_routes SET wake_at=clock_timestamp()-interval '1 second' "
                "WHERE organization_id=:org AND job_id=:job"
            ),
            params,
        )
        assert route.rowcount == 1


def duplicate_delivery(command):
    with create_celery() as app:
        app.send_task(PARSE_TASK, args=[str(command.job_id)], queue=QUEUE, ignore_result=True)
        # The check stack has one worker slot. The following probe on the same
        # queue proves the preceding duplicate reached the worker.
        probe_id, _ = submit_probe(app)
        await_probe(app, probe_id, timeout=12)


def test_dispatch_parses_exact_original_once_and_keeps_only_counts(
    live_upload, direct_clients, runtime
):
    owner, _, _, bank, _ = live_upload
    own = bank()
    browser = direct_clients()
    headers = login(browser, DIRECT_ORIGIN, own)
    payload = (
        f'\ufeffevent;amount\r\n"{PRIVATE_SOURCE_VALUE};one";10\r\n"multi\nline";20\r\n'
    ).encode()
    response = upload(browser, headers, branch=own.branch, key=str(uuid4()), payload=payload)
    original = successful_upload(response, payload, 1)
    latest = upload(
        browser,
        headers,
        branch=own.branch,
        key=str(uuid4()),
        payload=CSV,
        dataset_id=original["dataset_id"],
    )
    assert successful_upload(latest, CSV, 2)["dataset_version_id"] != original["dataset_version_id"]
    command = parse_request(original).model_copy(update={"delimiter": "semicolon"})
    versions = {row["id"]: row for row in rows(owner, own, "dataset_versions")}
    assert enqueue(runtime, browser, command) == command.job_id

    job = wait_for_terminal(owner, own, command)
    (attempt,) = attempts_for(owner, own, command)
    (event,) = job_rows(owner, own, "outbox_events", command.job_id)
    assert (job["state"], job["error_code"], job["parsed_rows"], job["parsed_columns"]) == (
        "succeeded",
        None,
        2,
        2,
    )
    assert (attempt["ordinal"], attempt["state"], attempt["error_code"]) == (1, "succeeded", None)
    assert event["published_at"] is not None
    assert job["created_at"] <= job["started_at"] <= job["finished_at"]
    assert attempt["started_at"] <= attempt["finished_at"]
    check_status(browser, command, job, [attempt])

    duplicate_delivery(command)
    assert current_job(owner, own, command) == job
    assert attempts_for(owner, own, command) == [attempt]
    assert job_rows(owner, own, "outbox_events", command.job_id) == [event]
    assert {row["id"]: row for row in rows(owner, own, "dataset_versions")} == versions


@pytest.mark.parametrize(
    ("fault", "error"),
    (
        ("invalid_csv", "INVALID_CSV"),
        ("checksum", "DATASET_SOURCE_MISMATCH"),
        ("revoked", "ACCESS_DENIED"),
    ),
)
def test_parse_failure_is_terminal_and_hides_source(
    live_upload, direct_clients, runtime, fault, error
):
    owner, store, _, bank, _ = live_upload
    own = bank()
    admin = direct_clients()
    admin_headers = login(admin, DIRECT_ORIGIN, own)
    browser, headers = admin, admin_headers
    if fault == "revoked":
        with signed_transaction(runtime, admin, write_access=True) as context:
            actor = create_staff(
                context,
                "analyst@example.com",
                SecretStr(own.password),
                AccessAssignment(roles=("bank_analyst",), branch_ids=(own.branch,)),
                uuid4(),
            )
        browser = direct_clients()
        headers = login(browser, DIRECT_ORIGIN, own, email=actor.email)
    payload = f'event,amount\n"{PRIVATE_SOURCE_VALUE}'.encode() if fault == "invalid_csv" else CSV
    response = upload(browser, headers, branch=own.branch, key=str(uuid4()), payload=payload)
    command = parse_request(successful_upload(response, payload, 1))
    if fault == "invalid_csv":
        assert enqueue(runtime, browser, command) == command.job_id
    else:
        enqueue_with_lost_publication(runtime, browser, command)

    (version,) = rows(owner, own, "dataset_versions")
    key = ObjectKey(version["storage_key"])
    if fault == "checksum":
        store.delete(key)
        altered = payload.replace(b",10\n", b",20\n")
        assert altered != payload and len(altered) == len(payload)
        store.put(key, BytesIO(altered), content_type="text/csv")
    elif fault == "revoked":
        with signed_transaction(runtime, admin, write_access=True) as context:
            change_staff_access(
                context,
                actor.id,
                AccessAssignment(roles=("bank_analyst",)),
                actor.authorization_version,
                uuid4(),
            )
        # A missing original would cause a retry if the worker skipped authorization.
        store.delete(key)
    if fault != "invalid_csv":
        wake_route(owner, own, command)

    job = wait_for_terminal(owner, own, command)
    (attempt,) = attempts_for(owner, own, command)
    assert (job["state"], job["error_code"], job["parsed_rows"], job["parsed_columns"]) == (
        "failed",
        error,
        None,
        None,
    )
    assert (attempt["ordinal"], attempt["state"], attempt["error_code"]) == (1, "failed", error)
    check_status(admin, command, job, [attempt])


def test_missing_original_retries_until_attempt_limit(live_upload, direct_clients, runtime):
    owner, store, _, bank, _ = live_upload
    own = bank()
    browser = direct_clients()
    headers = login(browser, DIRECT_ORIGIN, own)
    command = parse_request(upload_original(browser, headers, own))
    (version,) = rows(owner, own, "dataset_versions")
    store.delete(ObjectKey(version["storage_key"]))
    assert enqueue(runtime, browser, command) == command.job_id

    job = wait_for_terminal(owner, own, command)
    attempts = attempts_for(owner, own, command)
    assert (job["state"], job["error_code"]) == ("failed", "SOURCE_UNAVAILABLE")
    assert [row["ordinal"] for row in attempts] == [1, 2, 3]
    assert all(
        (row["state"], row["error_code"]) == ("failed", "SOURCE_UNAVAILABLE") for row in attempts
    )
    for previous, later in zip(attempts, attempts[1:]):
        assert previous["finished_at"] <= later["started_at"]
    check_status(browser, command, job, attempts)


def test_dispatch_recovers_a_lost_publication(live_upload, direct_clients, runtime):
    owner, _, _, bank, _ = live_upload
    own = bank()
    browser = direct_clients()
    headers = login(browser, DIRECT_ORIGIN, own)
    command = parse_request(upload_original(browser, headers, own))
    enqueue_with_lost_publication(runtime, browser, command)
    (before,) = job_rows(owner, own, "outbox_events", command.job_id)
    assert before["published_at"] is not None
    assert current_job(owner, own, command)["state"] == "queued"
    assert not attempts_for(owner, own, command)

    wake_route(owner, own, command)
    assert wait_for_terminal(owner, own, command)["state"] == "succeeded"
    (attempt,) = attempts_for(owner, own, command)
    (after,) = job_rows(owner, own, "outbox_events", command.job_id)
    assert (attempt["ordinal"], attempt["state"]) == (1, "succeeded")
    assert after["published_at"] > before["published_at"]


def test_dispatch_recovers_an_expired_worker_attempt(live_upload, direct_clients, runtime):
    owner, _, _, bank, _ = live_upload
    own = bank()
    browser = direct_clients()
    headers = login(browser, DIRECT_ORIGIN, own)
    command = parse_request(upload_original(browser, headers, own))
    with signed_transaction(runtime, browser) as context:
        assert enqueue_parse_job(context, command) == command.job_id
        first = context.connection.scalar(
            text("SELECT app.claim_parse_job(:job)"), {"job": command.job_id}
        )
        assert first is not None

    duplicate_delivery(command)
    (running,) = attempts_for(owner, own, command)
    assert current_job(owner, own, command)["state"] == "running"
    assert (running["id"], running["state"]) == (first, "running")

    wake_route(owner, own, command, expire_attempt=True)
    job = wait_for_terminal(owner, own, command)
    attempts = attempts_for(owner, own, command)
    assert (job["state"], job["parsed_rows"], job["parsed_columns"]) == ("succeeded", 1, 2)
    assert [(row["ordinal"], row["state"], row["error_code"]) for row in attempts] == [
        (1, "failed", "PROCESSING_TIMEOUT"),
        (2, "succeeded", None),
    ]
    assert attempts[0]["id"] == first
    check_status(browser, command, job, attempts)


def test_upload_dispatches_and_replays_the_same_job(live_upload, direct_clients):
    owner, _, _, bank, _ = live_upload
    own, foreign = bank(), bank()
    browser, other = direct_clients(), direct_clients()
    headers = login(browser, DIRECT_ORIGIN, own)
    login(other, DIRECT_ORIGIN, foreign)
    payload = b'event;amount\n"semi;colon";10\n'
    key = str(uuid4())

    response = upload(
        browser, headers, branch=own.branch, key=key, payload=payload, delimiter="semicolon"
    )
    receipt = successful_upload(response, payload, 1)
    command = parse_request(receipt).model_copy(update={"job_id": UUID(receipt["job_id"])})
    job = wait_for_terminal(owner, own, command)
    assert (job["state"], job["delimiter"], job["parsed_rows"], job["parsed_columns"]) == (
        "succeeded",
        "semicolon",
        1,
        2,
    )
    check_status(browser, command, job, attempts_for(owner, own, command))
    assert_error(other.get(receipt["status_url"]), 404, "NOT_FOUND")

    replay = upload(
        browser, headers, branch=own.branch, key=key, payload=payload, delimiter="semicolon"
    )
    assert successful_upload(replay, payload, 1) == receipt
    conflict = upload(
        browser, headers, branch=own.branch, key=key, payload=payload, delimiter="comma"
    )
    assert_error(conflict, 409, "IDEMPOTENCY_CONFLICT")
    events = audit_for_requests(owner, own, (UUID(response.headers["x-request-id"]),))
    assert {(event["action"], str(event["resource_id"])) for event in events} == {
        ("dataset.upload", receipt["dataset_version_id"]),
        ("job.queue", receipt["job_id"]),
    }


def test_completed_legacy_upload_replays_without_creating_a_job(live_upload, direct_clients):
    owner, _, _, bank, _ = live_upload
    own = bank()
    browser = direct_clients()
    headers = login(browser, DIRECT_ORIGIN, own)
    key = str(uuid4())
    receipt = successful_upload(upload(browser, headers, branch=own.branch, key=key), TEST_CSV, 1)
    legacy_request = (
        "csv-v1",
        str(own.branch),
        "applications",
        "Заявки.csv",
        None,
        len(TEST_CSV),
        receipt["checksum"],
    )
    legacy_hash = sha256(json.dumps(legacy_request, separators=(",", ":")).encode()).hexdigest()
    with tenant_transaction(owner, own.id) as connection:
        connection.execute(
            text(
                "UPDATE app.dataset_uploads SET request_hash=:request, result_job_id=NULL "
                "WHERE organization_id=:org AND idempotency_key_hash=:key"
            ),
            {"org": own.id, "request": legacy_hash, "key": sha256(key.encode()).hexdigest()},
        )

    replay = upload(browser, headers, branch=own.branch, key=key)
    assert replay.status_code == 201
    assert replay.json() == receipt | {"job_id": None, "status_url": None}
    assert not audit_for_requests(owner, own, (UUID(replay.headers["x-request-id"]),))
