"""Durable job enqueue and status with the real PostgreSQL and HTTP boundaries."""

from contextlib import contextmanager
from datetime import datetime, timedelta
from time import monotonic, sleep
from uuid import UUID, uuid4

import pytest
from app.db.connection import database_engine
from app.db.tenant import tenant_transaction
from app.modules.audit.service import AuditWriteError
from app.modules.auth.sessions.config import load_codec
from app.modules.auth.sessions.service import authenticated_transaction
from app.modules.jobs.enqueue import JobQueueError, enqueue_parse_job
from app.modules.jobs.schemas import ParseJobRequest
from dataset_mapping_http import DIRECT_ORIGIN
from dataset_mapping_http import direct_clients as direct_clients
from dataset_upload_http import (
    add_staff,
    assert_error,
    audit_fault,
    audit_for_requests,
    login,
    rows,
    successful_upload,
    upload,
)
from dataset_upload_http import live_upload as live_upload
from pydantic import SecretStr
from sqlalchemy import text

JOB_TABLES = ("jobs", "job_attempts", "outbox_events")
PRIVATE_SOURCE_VALUE = "SYNTHETIC-PRIVATE-JOB-VALUE"
CSV = f"event,amount\n{PRIVATE_SOURCE_VALUE},10\n".encode()


class RollbackProbe(Exception):
    """Abort the authenticated transaction after a successful enqueue."""


@pytest.fixture
def runtime():
    engine = database_engine("runtime")
    try:
        yield engine
    finally:
        engine.dispose()


@contextmanager
def signed_transaction(runtime, browser, *, write_access=False):
    token = SecretStr(browser.cookies["__Host-finsight-access"])
    with authenticated_transaction(
        runtime, token, load_codec(), write_access=write_access
    ) as context:
        yield context


def enqueue(runtime, browser, command):
    with signed_transaction(runtime, browser) as context:
        return enqueue_parse_job(context, command)


def enqueue_with_lost_publication(runtime, browser, command):
    """Commit a newly queued job as published without sending its message."""
    with signed_transaction(runtime, browser) as context:
        assert enqueue_parse_job(context, command) == command.job_id
        connection = context.connection
        params = {"org": context.access.organization_id, "job": command.job_id}
        publication = text(
            "SELECT published_at FROM app.outbox_events WHERE organization_id=:org AND job_id=:job"
        )
        assert connection.execute(publication, params).scalar_one() is None
        assert connection.scalar(text("SELECT app.lock_job_dispatch(:job)"), params) is True
        assert connection.scalar(text("SELECT app.mark_job_dispatch(:job, true)"), params) is True
        published_at = connection.execute(publication, params).scalar_one()
        assert published_at is not None
        return published_at


def upload_original(browser, headers, bank):
    response = upload(browser, headers, branch=bank.branch, key=str(uuid4()), payload=CSV)
    return successful_upload(response, CSV, 1)


def parse_request(original):
    return ParseJobRequest(
        job_id=uuid4(),
        dataset_version_id=UUID(original["dataset_version_id"]),
        delimiter="comma",
        request_id=uuid4(),
    )


def job_rows(owner, bank, table, job_id):
    assert table in JOB_TABLES
    column = "id" if table == "jobs" else "job_id"
    with tenant_transaction(owner, bank.id) as connection:
        return (
            connection.execute(
                text(f"SELECT * FROM app.{table} WHERE organization_id=:org AND {column}=:job"),
                {"org": bank.id, "job": job_id},
            )
            .mappings()
            .all()
        )


def current_job(owner, bank, job_id):
    (job,) = job_rows(owner, bank, "jobs", job_id)
    assert job["id"] == job_id
    return job


def wait_for_terminal(owner, bank, job_id):
    # Include one durable re-publication window plus the bounded file operation.
    deadline = monotonic() + 55
    while True:
        job = current_job(owner, bank, job_id)
        if job["state"] in ("succeeded", "failed", "cancelled"):
            return job
        if monotonic() >= deadline:
            pytest.fail(f"CSV job did not reach a terminal state (last state: {job['state']})")
        sleep(0.2)


def test_parse_enqueue_is_atomic_idempotent_and_audited(live_upload, direct_clients, runtime):
    owner, _, _, bank, _ = live_upload
    own = bank()
    browser = direct_clients()
    headers = login(browser, DIRECT_ORIGIN, own)
    original = upload_original(browser, headers, own)
    command = parse_request(original)
    versions = rows(owner, own, "dataset_versions")

    with pytest.raises(RollbackProbe), signed_transaction(runtime, browser) as context:
        assert enqueue_parse_job(context, command) == command.job_id
        raise RollbackProbe()
    for table in JOB_TABLES:
        assert not job_rows(owner, own, table, command.job_id)
    assert not audit_for_requests(owner, own, (command.request_id,))

    with audit_fault(owner, own, action="job.queue"), pytest.raises(AuditWriteError):
        enqueue(runtime, browser, command)
    for table in JOB_TABLES:
        assert not job_rows(owner, own, table, command.job_id)
    assert not audit_for_requests(owner, own, (command.request_id,))

    published_at = enqueue_with_lost_publication(runtime, browser, command)
    replay = command.model_copy(update={"request_id": uuid4()})
    assert enqueue(runtime, browser, replay) == command.job_id
    conflict = replay.model_copy(update={"delimiter": "tab", "request_id": uuid4()})
    with pytest.raises(JobQueueError) as rejected:
        enqueue(runtime, browser, conflict)
    assert (rejected.value.status, rejected.value.code) == (409, "JOB_REQUEST_CONFLICT")

    (job,) = job_rows(owner, own, "jobs", command.job_id)
    (dataset,) = rows(owner, own, "datasets")
    assert dict(job) == {
        "id": command.job_id,
        "organization_id": own.id,
        "branch_id": own.branch,
        "requested_by": dataset["uploaded_by"],
        "dataset_version_id": command.dataset_version_id,
        "kind": "parse_file",
        "delimiter": "comma",
        "state": "queued",
        "created_at": job["created_at"],
        "started_at": None,
        "finished_at": None,
        "error_code": None,
        "parsed_rows": None,
        "parsed_columns": None,
    }
    assert job["created_at"].utcoffset() is not None
    assert not job_rows(owner, own, "job_attempts", command.job_id)
    (event,) = job_rows(owner, own, "outbox_events", command.job_id)
    assert dict(event) == {
        "id": event["id"],
        "organization_id": own.id,
        "branch_id": own.branch,
        "job_id": command.job_id,
        "event_type": "job.requested",
        "created_at": event["created_at"],
        "available_at": event["created_at"],
        "published_at": published_at,
    }
    (audit,) = audit_for_requests(
        owner, own, (command.request_id, replay.request_id, conflict.request_id)
    )
    assert dict(audit) == {
        "organization_id": own.id,
        "actor_kind": "user",
        "actor_id": dataset["uploaded_by"],
        "branch_id": own.branch,
        "action": "job.queue",
        "resource_type": "job",
        "resource_id": command.job_id,
        "outcome": "succeeded",
        "request_id": command.request_id,
        "metadata": {"changed_fields": []},
    }
    assert rows(owner, own, "dataset_versions") == versions


def status_path(command):
    return f"/api/v1/jobs/{command.job_id}"


def parsed_timestamp(value):
    return datetime.fromisoformat(value) if value is not None else None


def assert_status(response, job, attempts):
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert PRIVATE_SOURCE_VALUE not in response.text
    data = response.json()
    dates = ("created_at", "started_at", "finished_at")
    normalized = data | {field: parsed_timestamp(data[field]) for field in dates}
    normalized["attempts"] = [
        attempt
        | {field: parsed_timestamp(attempt[field]) for field in ("started_at", "finished_at")}
        for attempt in data["attempts"]
    ]
    assert normalized == {
        "job_id": str(job["id"]),
        "kind": job["kind"],
        "state": job["state"],
        "dataset_version_id": str(job["dataset_version_id"]),
        "created_at": job["created_at"],
        "started_at": job["started_at"],
        "finished_at": job["finished_at"],
        "error_code": job["error_code"],
        "attempts": attempts,
    }


def seed_failed_attempts(owner, bank, queued):
    """Seed deliberately unordered history before the postponed delivery."""
    codes = ("SOURCE_UNAVAILABLE", "PROCESSING_TIMEOUT", "INVALID_CSV")
    attempts = []
    for ordinal, code in enumerate(codes, start=1):
        started = queued["created_at"] + timedelta(seconds=ordinal * 4)
        attempts.append(
            {
                "ordinal": ordinal,
                "state": "failed",
                "started_at": started,
                "finished_at": started + timedelta(seconds=2),
                "error_code": code,
            }
        )
    failed = dict(queued) | {
        "state": "failed",
        "started_at": attempts[0]["started_at"],
        "finished_at": attempts[-1]["finished_at"],
        "error_code": attempts[-1]["error_code"],
    }
    scope = {"org": bank.id, "branch": bank.branch, "job": queued["id"]}
    with tenant_transaction(owner, bank.id) as connection:
        connection.execute(
            text(
                "UPDATE app.jobs SET state=:state, started_at=:started_at, "
                "finished_at=:finished_at, error_code=:error_code "
                "WHERE organization_id=:org AND branch_id=:branch AND id=:job"
            ),
            scope
            | {
                field: failed[field]
                for field in ("state", "started_at", "finished_at", "error_code")
            },
        )
        connection.execute(
            text(
                "INSERT INTO app.job_attempts "
                "(organization_id,branch_id,job_id,ordinal,state,"
                "started_at,finished_at,error_code) "
                "VALUES(:org,:branch,:job,:ordinal,:state,:started_at,:finished_at,:error_code)"
            ),
            [scope | attempt for attempt in reversed(attempts)],
        )
    return failed, attempts


def test_job_status_is_private_scoped_and_returns_ordered_attempts(
    live_upload, direct_clients, runtime
):
    owner, _, origin, bank, edge_client = live_upload
    own, foreign = bank(), bank()
    admin = edge_client()
    admin_headers = login(admin, origin, own)
    analyst_email, analyst_id = add_staff(admin, admin_headers, own, "bank_analyst")
    peer_email, peer_id = add_staff(
        admin, admin_headers, own, "bank_analyst", email="other-analyst@example.com"
    )
    viewer_email, viewer_id = add_staff(admin, admin_headers, own, "viewer")
    analyst, peer, viewer, other_admin = (direct_clients() for _ in range(4))
    analyst_headers = login(analyst, DIRECT_ORIGIN, own, email=analyst_email)
    login(peer, DIRECT_ORIGIN, own, email=peer_email)
    login(viewer, DIRECT_ORIGIN, own, email=viewer_email)
    login(other_admin, DIRECT_ORIGIN, foreign)
    original = upload_original(analyst, analyst_headers, own)
    # The automatic upload job shares the organization lock used by access changes.
    assert wait_for_terminal(owner, own, UUID(original["job_id"]))["state"] == "succeeded"
    command = parse_request(original)
    enqueue_with_lost_publication(runtime, analyst, command)
    (queued,) = job_rows(owner, own, "jobs", command.job_id)
    path = status_path(command)
    assert_status(admin.get(path), queued, [])
    assert_status(analyst.get(path), queued, [])

    assert_error(edge_client().get(path), 401, "UNAUTHENTICATED")
    assert admin.post(path).status_code == 404
    assert_error(admin.get(path, params={"include_payload": "true"}), 400, "BAD_REQUEST")
    not_requester = peer.get(path)
    no_capability = viewer.get(path)
    cross_org = other_admin.get(path)
    assert_error(not_requester, 404, "NOT_FOUND")
    assert_error(no_capability, 403, "FORBIDDEN")
    assert_error(cross_org, 404, "NOT_FOUND")
    assert_error(admin.get(f"/api/v1/jobs/{uuid4()}"), 404, "NOT_FOUND")

    failed, attempts = seed_failed_attempts(owner, own, queued)
    admin_failed = admin.get(path)
    assert_status(admin_failed, failed, attempts)
    assert not audit_for_requests(owner, own, (UUID(admin_failed.headers["x-request-id"]),))
    with audit_fault(owner, own, action="access.check"):
        assert_error(viewer.get(path), 503, "JOB_STATUS_UNAVAILABLE")

    update = admin.put(
        f"/api/v1/users/{analyst_id}/access",
        headers=admin_headers,
        json={
            "expected_authorization_version": "1",
            "assignment": {
                "roles": ["bank_analyst"],
                "scope_mode": "assigned",
                "branch_ids": [],
                "permissions": [],
            },
        },
    )
    assert update.status_code == 200
    assert_error(analyst.get(path), 401, "UNAUTHENTICATED")
    refreshed = direct_clients()
    login(refreshed, DIRECT_ORIGIN, own, email=analyst_email)
    lost_branch = refreshed.get(path)
    assert_error(lost_branch, 404, "NOT_FOUND")
    assert_status(admin.get(path), failed, attempts)

    denials = {
        UUID(response.headers["x-request-id"]): actor
        for response, actor in (
            (not_requester, peer_id),
            (no_capability, viewer_id),
            (lost_branch, analyst_id),
        )
    }
    events = audit_for_requests(owner, own, denials)
    assert len(events) == len(denials)
    for event in events:
        assert dict(event) == {
            "organization_id": own.id,
            "actor_kind": "user",
            "actor_id": denials[event["request_id"]],
            "branch_id": None,
            "action": "access.check",
            "resource_type": "organization",
            "resource_id": own.id,
            "outcome": "denied",
            "request_id": event["request_id"],
            "metadata": {"changed_fields": [], "reason_code": "NOT_AUTHORIZED"},
        }
    cross_org_id = UUID(cross_org.headers["x-request-id"])
    assert not audit_for_requests(owner, own, (cross_org_id,))
    (foreign_audit,) = audit_for_requests(owner, foreign, (cross_org_id,))
    assert foreign_audit["resource_id"] == foreign.id
    assert foreign_audit["resource_type"] == "organization"
    assert foreign_audit["branch_id"] is None
