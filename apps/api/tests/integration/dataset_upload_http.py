"""CSV upload through the actual edge, with real PostgreSQL and private S3."""

import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
from http.client import HTTPConnection
from io import BytesIO
from threading import Barrier
from urllib.parse import urlencode, urlsplit
from uuid import UUID, uuid4

import httpx2 as httpx
import pytest
from app.db.connection import database_engine
from app.db.tenant import tenant_transaction
from app.storage.adapter import ObjectKey, S3ObjectStore
from auth_fixture import create_fixture, remove_fixture
from sqlalchemy import text

PATH = "/api/v1/datasets/uploads"
AUTH = "/api/v1/auth"
CSV = "заявка,сумма\nA-001,1250\n".encode()
OTHER_CSV = b"application,amount\nA-002,1750\n"
TEST_TABLES = ("dataset_uploads", "dataset_versions", "datasets")


@dataclass(frozen=True)
class Bank:
    id: UUID
    branch: UUID
    slug: str
    email: str
    password: str = field(repr=False)


def object_keys(store, bank):
    prefix = f"organizations/{bank.id}/objects/"
    paginator = store._client.get_paginator("list_objects_v2")
    keys = set()
    for page in paginator.paginate(Bucket=store.settings.s3_bucket, Prefix=prefix):
        for item in page.get("Contents", []):
            key = ObjectKey(item["Key"])
            assert key.value.startswith(prefix)
            keys.add(key)
    return keys


def remove_upload_fixture(owner, store, bank):
    # The UUID and slug both come from this test's bootstrap. Scope storage cleanup
    # before deleting identity so an object failure remains traceable.
    assert bank.slug.startswith("auth-smoke-") and len(bank.slug) == 43
    with tenant_transaction(owner, bank.id) as c:
        assert (
            c.scalar(text("SELECT slug FROM app.organizations WHERE id=:id"), {"id": bank.id})
            == bank.slug
        )
    for key in object_keys(store, bank):
        store.delete(key)
    assert not object_keys(store, bank)
    with tenant_transaction(owner, bank.id) as c:
        c.execute(
            text("SELECT id FROM app.jobs WHERE organization_id=:org FOR UPDATE"), {"org": bank.id}
        )
        for table in (
            "dataset_uploads",
            "job_attempts",
            "outbox_events",
            "jobs",
            "branch_release_heads",
            "release_publications",
            "release_validations",
            "coverage_controls",
            "data_releases",
            "staged_disbursements",
            "import_runs",
            "quality_reports",
            "dataset_mappings",
            "dataset_versions",
            "datasets",
        ):
            c.execute(text(f"DELETE FROM app.{table} WHERE organization_id=:org"), {"org": bank.id})
    remove_fixture(str(bank.id), bank.slug)


@pytest.fixture
def live_upload():
    origin = os.environ["FINSIGHT_HTTP_TEST_ORIGIN"]
    with ExitStack() as stack:
        owner = database_engine("migrator")
        stack.callback(owner.dispose)
        store = stack.enter_context(S3ObjectStore())
        store.check()

        def bank():
            data = create_fixture()
            value = Bank(
                UUID(data["organization_id"]),
                UUID(data["branch_id"]),
                data["organization_slug"],
                data["email"],
                data["password"],
            )
            stack.callback(remove_upload_fixture, owner, store, value)
            return value

        def client():
            return stack.enter_context(
                httpx.Client(
                    base_url="http://auth-edge:3000",
                    headers={"Host": urlsplit(origin).netloc},
                    timeout=20,
                    trust_env=False,
                )
            )

        yield owner, store, origin, bank, client


def mutation_headers(client, origin):
    response = client.get(AUTH + "/csrf")
    assert response.status_code == 200
    return {"Origin": origin, "X-CSRF-Token": response.json()["csrf_token"]}


def login(client, origin, bank, *, email=None):
    response = client.post(
        AUTH + "/login",
        headers=mutation_headers(client, origin),
        json={
            "organization_slug": bank.slug,
            "email": email if email is not None else bank.email,
            "password": bank.password,
        },
    )
    assert response.status_code == 200
    return mutation_headers(client, origin)


def add_staff(client, headers, bank, role, *, permissions=(), email=None):
    if email is None:
        email = f"{role}@example.com"
    response = client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "email": email,
            "password": bank.password,
            "assignment": {
                "roles": [role],
                "scope_mode": "assigned",
                "branch_ids": [str(bank.branch)],
                "permissions": list(permissions),
            },
        },
    )
    assert response.status_code == 201
    return email, UUID(response.json()["id"])


def upload(client, headers, *, branch, key, payload=CSV, **changes):
    params = {"branch_id": str(branch), "kind": "applications", "file_name": "Заявки.csv"}
    return client.post(
        PATH,
        params=params | changes,
        headers={"Content-Type": "text/csv", "Idempotency-Key": key} | headers,
        content=payload,
    )


def rows(owner, bank, table):
    assert table in (*TEST_TABLES, "release_publications", "branch_release_heads")
    with tenant_transaction(owner, bank.id) as c:
        return (
            c.execute(
                text(f"SELECT * FROM app.{table} WHERE organization_id=:org"), {"org": bank.id}
            )
            .mappings()
            .all()
        )


def audit(owner, bank):
    with tenant_transaction(owner, bank.id) as c:
        return (
            c.execute(
                text(
                    "SELECT actor_id,branch_id,resource_type,resource_id,"
                    "outcome,request_id,metadata "
                    "FROM app.audit_logs WHERE organization_id=:org AND action='dataset.upload'"
                ),
                {"org": bank.id},
            )
            .mappings()
            .all()
        )


def audit_for_requests(owner, bank, request_ids):
    with tenant_transaction(owner, bank.id) as c:
        return (
            c.execute(
                text(
                    "SELECT organization_id,actor_kind,actor_id,branch_id,action,resource_type,"
                    "resource_id,outcome,request_id,metadata FROM app.audit_logs "
                    "WHERE organization_id=:org AND request_id=ANY(:requests)"
                ),
                {"org": bank.id, "requests": list(request_ids)},
            )
            .mappings()
            .all()
        )


def successful_upload(response, payload, ordinal):
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data == {
        "dataset_id": str(UUID(data["dataset_id"])),
        "dataset_version_id": str(UUID(data["dataset_version_id"])),
        "ordinal": ordinal,
        "state": "uploaded",
        "checksum": sha256(payload).hexdigest(),
        "size": len(payload),
        "job_id": str(UUID(data["job_id"])),
        "status_url": f"/api/v1/jobs/{data['job_id']}",
    }
    return data


def assert_error(response, status, code):
    assert response.status_code == status
    body = response.json()
    assert body["code"] == code
    assert body["request_id"] == response.headers["x-request-id"]
    assert set(body) == {"code", "message", "request_id", "details"}
    assert response.headers["cache-control"] == "no-store"


def assert_blob(store, key, payload):
    destination = BytesIO()
    info = store.get(key, destination)
    assert destination.getvalue() == payload
    assert info.sha256 == sha256(payload).hexdigest()
    assert info.size == len(payload)
    assert info.content_type == "text/csv"


def assert_oversize_declared_body_is_refused(origin, branch):
    query = urlencode(
        {"branch_id": str(branch), "kind": "applications", "file_name": "oversize.csv"}
    )
    # Send only headers. Expect/Continue lets the server reject an oversized request
    # without either allocating the body or changing an authenticated client's cookies.
    with closing(HTTPConnection("auth-edge", 3000, timeout=5)) as connection:
        connection.putrequest("POST", PATH + "?" + query, skip_host=True)
        for name, value in {
            "Host": urlsplit(origin).netloc,
            "Origin": origin,
            "Content-Type": "text/csv",
            "Content-Length": str(25 * 1024 * 1024 + 1),
            "Idempotency-Key": str(uuid4()),
            "Expect": "100-continue",
            "Connection": "close",
        }.items():
            connection.putheader(name, value)
        connection.endheaders()
        response = connection.getresponse()
        assert response.status == 413
        error = json.loads(response.read())
        assert error["code"] == "REQUEST_TOO_LARGE"
        assert error["request_id"] == response.getheader("X-Request-ID")


def test_upload_stores_original_versions_and_replays_the_same_result(live_upload):
    owner, store, origin, bank, client = live_upload
    own = bank()
    browser = client()
    headers = login(browser, origin, own)
    first_key = str(uuid4())
    first_response = upload(browser, headers, branch=own.branch, key=first_key)
    first = successful_upload(first_response, CSV, 1)
    replay = upload(browser, headers, branch=own.branch, key=first_key)
    assert successful_upload(replay, CSV, 1) == first
    for mismatch in ({"payload": OTHER_CSV}, {"file_name": "renamed.csv"}, {"kind": "decisions"}):
        assert_error(
            upload(browser, headers, branch=own.branch, key=first_key, **mismatch),
            409,
            "IDEMPOTENCY_CONFLICT",
        )
    second_key = str(uuid4())
    second_response = upload(
        browser,
        headers,
        branch=own.branch,
        key=second_key,
        payload=OTHER_CSV,
        dataset_id=first["dataset_id"],
    )
    second = successful_upload(second_response, OTHER_CSV, 2)
    assert second["dataset_id"] == first["dataset_id"]
    assert first["dataset_version_id"] != second["dataset_version_id"]

    (dataset,) = rows(owner, own, "datasets")
    assert str(dataset["id"]) == first["dataset_id"]
    assert dataset["branch_id"] == own.branch and dataset["kind"] == "applications"
    version_rows = sorted(rows(owner, own, "dataset_versions"), key=lambda row: row["ordinal"])
    assert len(version_rows) == 2
    keys = set()
    for stored, expected, payload in zip(
        version_rows, (first, second), (CSV, OTHER_CSV), strict=True
    ):
        assert str(stored["id"]) == expected["dataset_version_id"]
        assert stored["dataset_id"] == dataset["id"] and stored["branch_id"] == own.branch
        assert stored["file_name"] == "Заявки.csv" and stored["state"] == "uploaded"
        assert stored["size"] == expected["size"] and stored["checksum"] == expected["checksum"]
        assert stored["schema_version"] == 1
        assert stored["record_count"] is None and stored["mapping_version"] is None
        key = ObjectKey(stored["storage_key"])
        assert_blob(store, key, payload)
        keys.add(key)
    assert object_keys(store, own) == keys and len(keys) == 2
    intents = rows(owner, own, "dataset_uploads")
    assert len(intents) == 2
    assert {intent["result_version_id"] for intent in intents} == {
        row["id"] for row in version_rows
    }
    assert {intent["storage_key"] for intent in intents} == {key.value for key in keys}
    assert {intent["idempotency_key_hash"] for intent in intents} == {
        sha256(key.encode("ascii")).hexdigest() for key in (first_key, second_key)
    }
    for intent in intents:
        assert intent["actor_id"] == dataset["uploaded_by"]
        assert re.fullmatch(r"[0-9a-f]{64}", intent["request_hash"])
    events = audit(owner, own)
    assert len(events) == 2
    assert {event["resource_id"] for event in events} == {row["id"] for row in version_rows}
    assert {str(event["request_id"]) for event in events} == {
        first_response.headers["x-request-id"],
        second_response.headers["x-request-id"],
    }
    for event in events:
        assert event["actor_id"] == dataset["uploaded_by"]
        assert event["branch_id"] == own.branch
        assert event["outcome"] == "succeeded" and event["resource_type"] == "dataset_version"
        assert event["metadata"] == {"changed_fields": []}


def test_upload_rejects_untrusted_requests_before_creating_objects_or_metadata(live_upload):
    owner, store, origin, bank, client = live_upload
    own, foreign = bank(), bank()
    anonymous, admin, analyst, viewer, other = (client() for _ in range(5))
    key = str(uuid4())
    assert anonymous.get(PATH).status_code == 404
    assert_oversize_declared_body_is_refused(origin, own.branch)
    assert_error(
        upload(anonymous, {"Origin": origin}, branch=own.branch, key=key), 401, "UNAUTHENTICATED"
    )
    headers = login(admin, origin, own)
    assert_error(upload(admin, {"Origin": origin}, branch=own.branch, key=key), 403, "FORBIDDEN")
    assert_error(
        upload(admin, headers | {"Origin": "https://foreign.invalid"}, branch=own.branch, key=key),
        403,
        "FORBIDDEN",
    )
    invalid_format = upload(
        admin, headers | {"Content-Type": "application/octet-stream"}, branch=own.branch, key=key
    )
    assert_error(invalid_format, 415, "UNSUPPORTED_MEDIA_TYPE")
    assert_error(
        upload(admin, headers, branch=own.branch, key=key, payload=b"\xff"), 422, "INVALID_CSV"
    )
    cross_tenant_branch = upload(admin, headers, branch=foreign.branch, key=key)
    assert_error(cross_tenant_branch, 404, "NOT_FOUND")
    assert (
        upload(admin, headers, branch=uuid4(), key=key).json()["message"]
        == cross_tenant_branch.json()["message"]
    )

    with tenant_transaction(owner, own.id) as c:
        admin_id = c.scalar(
            text("SELECT id FROM app.users WHERE organization_id=:org AND normalized_email=:email"),
            {"org": own.id, "email": own.email},
        )
        assert isinstance(admin_id, UUID)
        inactive, hidden = uuid4(), uuid4()
        c.execute(
            text(
                "INSERT INTO app.branches(id,organization_id,branch_code,name,status) "
                "VALUES(:id,:org,:code,'Synthetic upload test branch',:status)"
            ),
            [
                {"id": inactive, "org": own.id, "code": "18", "status": "inactive"},
                {"id": hidden, "org": own.id, "code": "19", "status": "active"},
            ],
        )
    assert_error(upload(admin, headers, branch=inactive, key=key), 404, "NOT_FOUND")
    analyst_email, analyst_id = add_staff(admin, headers, own, "bank_analyst")
    viewer_email, viewer_id = add_staff(admin, headers, own, "viewer")
    analyst_headers = login(analyst, origin, own, email=analyst_email)
    viewer_headers = login(viewer, origin, own, email=viewer_email)
    hidden_branch = upload(analyst, analyst_headers, branch=hidden, key=key)
    assert_error(hidden_branch, 404, "NOT_FOUND")
    missing_capability = upload(viewer, viewer_headers, branch=own.branch, key=key)
    assert_error(missing_capability, 403, "FORBIDDEN")

    other_headers = login(other, origin, foreign)
    foreign_dataset = successful_upload(
        upload(other, other_headers, branch=foreign.branch, key=key), CSV, 1
    )
    cross_tenant_dataset = upload(
        admin, headers, branch=own.branch, key=key, dataset_id=foreign_dataset["dataset_id"]
    )
    assert_error(cross_tenant_dataset, 404, "NOT_FOUND")
    denied_actors = {
        UUID(response.headers["x-request-id"]): actor
        for response, actor in (
            (cross_tenant_branch, admin_id),
            (hidden_branch, analyst_id),
            (missing_capability, viewer_id),
            (cross_tenant_dataset, admin_id),
        )
    }
    denials = audit_for_requests(owner, own, denied_actors)
    assert len(denials) == len(denied_actors)
    assert {event["request_id"] for event in denials} == denied_actors.keys()
    for event in denials:
        assert dict(event) == {
            "organization_id": own.id,
            "actor_kind": "user",
            "actor_id": denied_actors[event["request_id"]],
            "branch_id": None,
            "action": "access.check",
            "resource_type": "organization",
            "resource_id": own.id,
            "outcome": "denied",
            "request_id": event["request_id"],
            "metadata": {"changed_fields": [], "reason_code": "NOT_AUTHORIZED"},
        }
    assert not audit_for_requests(owner, foreign, denied_actors)
    for table in TEST_TABLES:
        assert not rows(owner, own, table)
    assert not object_keys(store, own) and not audit(owner, own)
    analyst_result = successful_upload(
        upload(analyst, analyst_headers, branch=own.branch, key=key), CSV, 1
    )
    admin_result = successful_upload(upload(admin, headers, branch=own.branch, key=key), CSV, 1)
    assert analyst_result["dataset_id"] != admin_result["dataset_id"]
    by_id = {str(dataset["id"]): dataset["uploaded_by"] for dataset in rows(owner, own, "datasets")}
    assert by_id[analyst_result["dataset_id"]] == analyst_id
    assert by_id[admin_result["dataset_id"]] != analyst_id


def test_upload_concurrent_replay_produces_one_version_and_blob(live_upload):
    owner, store, origin, bank, client = live_upload
    own = bank()
    browsers = (client(), client())
    headers = tuple(login(browser, origin, own) for browser in browsers)
    key = str(uuid4())
    start = Barrier(2, timeout=4)

    def race(index):
        start.wait()
        return upload(browsers[index], headers[index], branch=own.branch, key=key)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = tuple(pool.map(race, (0, 1)))
    completed = [
        successful_upload(response, CSV, 1) for response in responses if response.status_code == 201
    ]
    assert completed
    expected = completed[0]
    for index, response in enumerate(responses):
        if response.status_code == 201:
            assert response.json() == expected
        else:
            assert response.status_code in (429, 503)
            if response.status_code == 429:
                assert int(response.headers["retry-after"]) >= 1
            retry = upload(browsers[index], headers[index], branch=own.branch, key=key)
            assert successful_upload(retry, CSV, 1) == expected
    assert all(len(rows(owner, own, table)) == 1 for table in TEST_TABLES)
    assert len(object_keys(store, own)) == len(audit(owner, own)) == 1


@contextmanager
def audit_fault(owner, bank, *, action="dataset.upload"):
    assert action in {
        "dataset.upload",
        "dataset.validate",
        "dataset.import",
        "dataset.preview",
        "dataset.map",
        "job.queue",
        "release.create",
        "release.validate",
        "release.control",
        "release.publish",
        "access.check",
    }
    name = "dataset_audit_fault_" + uuid4().hex
    with owner.begin() as c:
        c.execute(text("SET LOCAL lock_timeout='3s'"))
        c.execute(
            text(
                f"CREATE FUNCTION app.{name}() RETURNS trigger LANGUAGE plpgsql AS $$ "
                "BEGIN RAISE EXCEPTION 'Synthetic dataset audit fault'; END $$"
            )
        )
        c.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE INSERT ON app.audit_logs FOR EACH ROW "
                f"WHEN (NEW.organization_id='{bank.id}'::uuid AND NEW.action='{action}') "
                f"EXECUTE FUNCTION app.{name}()"
            )
        )
    try:
        yield
    finally:
        with owner.begin() as c:
            c.execute(text(f"DROP TRIGGER {name} ON app.audit_logs"))
            c.execute(text(f"DROP FUNCTION app.{name}()"))


@pytest.mark.parametrize("audit_action", ["dataset.upload", "job.queue"])
def test_upload_resumes_own_s3_object_after_atomic_audit_rollback(live_upload, audit_action):
    owner, store, origin, bank, client = live_upload
    own = bank()
    browser = client()
    headers = login(browser, origin, own)
    key = str(uuid4())
    with audit_fault(owner, own, action=audit_action):
        response = upload(browser, headers, branch=own.branch, key=key)
        assert_error(response, 503, "UPLOAD_UNAVAILABLE")
    assert not rows(owner, own, "datasets") and not rows(owner, own, "dataset_versions")
    assert not audit(owner, own)
    (intent,) = rows(owner, own, "dataset_uploads")
    assert intent["result_version_id"] is None and intent["result_job_id"] is None
    assert not audit_for_requests(owner, own, (UUID(response.headers["x-request-id"]),))
    original = ObjectKey(intent["storage_key"])
    assert object_keys(store, own) == {original}
    assert_blob(store, original, CSV)

    retry = upload(browser, headers, branch=own.branch, key=key)
    recovered = successful_upload(retry, CSV, 1)
    (resolved,) = rows(owner, own, "dataset_uploads")
    assert resolved["storage_key"] == original.value
    assert str(resolved["result_version_id"]) == recovered["dataset_version_id"]
    assert str(resolved["result_job_id"]) == recovered["job_id"]
    assert object_keys(store, own) == {original}
    assert_blob(store, original, CSV)
    replay = upload(browser, headers, branch=own.branch, key=key)
    assert successful_upload(replay, CSV, 1) == recovered
    (event,) = audit(owner, own)
    assert str(event["request_id"]) == retry.headers["x-request-id"]


def test_upload_replay_does_not_recreate_a_missing_completed_original(live_upload):
    owner, store, origin, bank, client = live_upload
    own = bank()
    browser = client()
    headers = login(browser, origin, own)
    key = str(uuid4())
    first = successful_upload(upload(browser, headers, branch=own.branch, key=key), CSV, 1)
    prior_rows = {table: rows(owner, own, table) for table in TEST_TABLES}
    prior_audit = audit(owner, own)
    (version,) = prior_rows["dataset_versions"]
    original = ObjectKey(version["storage_key"])
    assert object_keys(store, own) == {original}
    store.delete(original)

    assert_error(upload(browser, headers, branch=own.branch, key=key), 503, "UPLOAD_UNAVAILABLE")
    assert not object_keys(store, own)
    assert {table: rows(owner, own, table) for table in TEST_TABLES} == prior_rows
    assert audit(owner, own) == prior_audit

    store.put(original, BytesIO(CSV), content_type="text/csv")
    replay = upload(browser, headers, branch=own.branch, key=key)
    assert successful_upload(replay, CSV, 1) == first
    assert object_keys(store, own) == {original}
    assert audit(owner, own) == prior_audit
