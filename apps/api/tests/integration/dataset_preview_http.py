"""CSV preview through the same-origin edge, PostgreSQL and private S3."""

from io import BytesIO
from ipaddress import IPv6Address
from uuid import UUID, uuid4

from app.core.config import Settings
from app.db.tenant import tenant_transaction
from app.main import create_app
from app.storage.adapter import ObjectKey
from dataset_mapping_http import DIRECT_ORIGIN
from dataset_mapping_http import direct_clients as direct_clients
from dataset_upload_http import (
    TEST_TABLES,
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
from fastapi.testclient import TestClient
from jobs_http import wait_for_terminal
from sqlalchemy import text

ROW_PERMISSION = "customer_evidence:read"


def preview_path(version):
    return f"/api/v1/datasets/{version['dataset_id']}/preview"


def preview(browser, version, delimiter="comma"):
    return browser.get(
        preview_path(version),
        params={"dataset_version_id": version["dataset_version_id"], "delimiter": delimiter},
    )


def upload_original(browser, headers, bank, payload, *, branch=None, dataset_id=None, ordinal=1):
    params = {"dataset_id": dataset_id} if dataset_id is not None else {}
    response = upload(
        browser,
        headers,
        branch=branch if branch is not None else bank.branch,
        key=str(uuid4()),
        payload=payload,
        **params,
    )
    return successful_upload(response, payload, ordinal)


def assert_preview(response, version, delimiter, columns, row_count, sample, *, truncated=False):
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "dataset_id": version["dataset_id"],
        "dataset_version_id": version["dataset_version_id"],
        "delimiter": delimiter,
        "columns": columns,
        "row_count": row_count,
        "rows": sample,
        "cells_truncated": truncated,
    }
    return UUID(response.headers["x-request-id"])


def revoke_preview_row_grant(admin, headers, bank, analyst_id):
    response = admin.put(
        f"/api/v1/users/{analyst_id}/access",
        headers=headers,
        json={
            "expected_authorization_version": "1",
            "assignment": {
                "roles": ["bank_analyst"],
                "scope_mode": "assigned",
                "branch_ids": [str(bank.branch)],
                "permissions": [],
            },
        },
    )
    assert response.status_code == 200
    assert response.json()["authorization_version"] == "2"


def test_preview_reads_the_requested_original_version_and_bounds_the_sample(
    live_upload, direct_clients
):
    owner, _, _, bank, _ = live_upload
    own = bank()
    admin, analyst = direct_clients(), direct_clients()
    headers = login(admin, DIRECT_ORIGIN, own)
    analyst_email, analyst_id = add_staff(
        admin, headers, own, "bank_analyst", permissions=(ROW_PERMISSION,)
    )
    login(analyst, DIRECT_ORIGIN, own, email=analyst_email)

    semicolon = (
        '\ufeffapplication;note\r\n"A;001";"line one\nline ""two"""\r\n'
        f'A-002;"{"Ж" * 129}"\r\n' + "".join(f"A-{index:03};plain\r\n" for index in range(3, 23))
    ).encode()
    first = upload_original(admin, headers, own, semicolon)
    second = upload_original(
        admin,
        headers,
        own,
        b"application,note\nNEW,second\n",
        dataset_id=first["dataset_id"],
        ordinal=2,
    )
    third = upload_original(
        admin,
        headers,
        own,
        b"application\tnote\nTAB\tliteral,semicolon;\n",
        dataset_id=first["dataset_id"],
        ordinal=3,
    )
    with tenant_transaction(owner, own.id) as connection:
        connection.execute(
            text("UPDATE app.branches SET status='inactive' WHERE organization_id=:org AND id=:id"),
            {"org": own.id, "id": own.branch},
        )
    before = {table: rows(owner, own, table) for table in TEST_TABLES}
    columns = ["application", "note"]
    old_sample = [
        ["A;001", 'line one\nline "two"'],
        ["A-002", "Ж" * 128],
        *[[f"A-{index:03}", "plain"] for index in range(3, 21)],
    ]
    request_versions = {
        assert_preview(
            preview(analyst, third, "tab"),
            third,
            "tab",
            columns,
            1,
            [["TAB", "literal,semicolon;"]],
        ): third,
        assert_preview(
            preview(analyst, first, "semicolon"),
            first,
            "semicolon",
            columns,
            22,
            old_sample,
            truncated=True,
        ): first,
        assert_preview(
            preview(analyst, second), second, "comma", columns, 1, [["NEW", "second"]]
        ): second,
    }
    events = audit_for_requests(owner, own, request_versions)
    assert {event["request_id"] for event in events} == request_versions.keys()
    assert len(events) == len(request_versions)
    for event in events:
        version = request_versions[event["request_id"]]
        assert dict(event) == {
            "organization_id": own.id,
            "actor_kind": "user",
            "actor_id": analyst_id,
            "branch_id": own.branch,
            "action": "dataset.preview",
            "resource_type": "dataset_version",
            "resource_id": UUID(version["dataset_version_id"]),
            "outcome": "succeeded",
            "request_id": event["request_id"],
            "metadata": {"changed_fields": []},
        }
    assert {table: rows(owner, own, table) for table in TEST_TABLES} == before


def test_preview_requires_an_explicit_row_grant_and_honors_its_revocation(live_upload):
    owner, _, origin, bank, client = live_upload
    own = bank()
    admin = client()
    headers = login(admin, origin, own)
    version = upload_original(admin, headers, own, b"application\nSYNTHETIC-PRIVATE-VALUE\n")
    # The worker takes the same organization lock that protects access changes.
    assert wait_for_terminal(owner, own, UUID(version["job_id"]))["state"] == "succeeded"
    columns = ["application"]

    redacted = preview(admin, version)
    assert_preview(redacted, version, "comma", columns, 1, None)
    assert "SYNTHETIC-PRIVATE-VALUE" not in redacted.text

    email, analyst_id = add_staff(
        admin, headers, own, "bank_analyst", permissions=(ROW_PERMISSION,)
    )
    old_session = client()
    login(old_session, origin, own, email=email)
    assert_preview(
        preview(old_session, version),
        version,
        "comma",
        columns,
        1,
        [["SYNTHETIC-PRIVATE-VALUE"]],
    )
    revoke_preview_row_grant(admin, headers, own, analyst_id)
    assert_error(preview(old_session, version), 401, "UNAUTHENTICATED")

    renewed = client()
    login(renewed, origin, own, email=email)
    response = preview(renewed, version)
    assert_preview(response, version, "comma", columns, 1, None)
    assert "SYNTHETIC-PRIVATE-VALUE" not in response.text


def test_revocation_during_source_read_hides_the_parse_error(live_upload, monkeypatch):
    owner, _, origin, bank, client = live_upload
    own = bank()
    admin = client()
    headers = login(admin, origin, own)
    payload = b"application,note\n" + b"A,ok\n" * 21 + b'B,"SYNTHETIC-PRIVATE-TAIL'
    version = upload_original(admin, headers, own, payload)
    job = wait_for_terminal(owner, own, UUID(version["job_id"]))
    assert (job["state"], job["error_code"]) == ("failed", "INVALID_CSV")
    email, analyst_id = add_staff(
        admin, headers, own, "bank_analyst", permissions=(ROW_PERMISSION,)
    )
    direct_origin = "https://preview-test.example"
    app = create_app(
        Settings(
            environment="test",
            auth_public_origin=direct_origin,
            auth_insecure_local=False,
            auth_edge_peer=None,
        )
    )
    peer = str(IPv6Address(int(IPv6Address("2001:db8::")) | (uuid4().int & ((1 << 96) - 1))))
    reads = []
    with TestClient(app, base_url=direct_origin, client=(peer, 50000)) as analyst:
        login(analyst, direct_origin, own, email=email)
        storage = app.state.health_resources.storage
        original_get = storage.get

        def revoke_then_read(key, destination, *, deadline=None):
            # Commit the access change after initial authorization and before reading the file.
            revoke_preview_row_grant(admin, headers, own, analyst_id)
            info = original_get(key, destination, deadline=deadline)
            reads.append(info)
            return info

        monkeypatch.setattr(storage, "get", revoke_then_read)
        revoked = preview(analyst, version)
    assert len(reads) == 1
    assert_error(revoked, 401, "UNAUTHENTICATED")
    assert revoked.json()["details"] == []
    assert "SYNTHETIC-PRIVATE-TAIL" not in revoked.text

    authorized = preview(admin, version)
    assert_error(authorized, 422, "INVALID_CSV")
    assert authorized.json()["details"] == ["row:23"]
    request_ids = tuple(UUID(r.headers["x-request-id"]) for r in (revoked, authorized))
    assert not any(
        event["action"] == "dataset.preview"
        for event in audit_for_requests(owner, own, request_ids)
    )


def test_preview_denies_unavailable_versions_and_audits_authenticated_denials(live_upload):
    owner, _, origin, bank, client = live_upload
    own, foreign = bank(), bank()
    admin, other_admin, analyst, viewer, anonymous = (client() for _ in range(5))
    headers = login(admin, origin, own)
    other_headers = login(other_admin, origin, foreign)
    analyst_email, analyst_id = add_staff(
        admin, headers, own, "bank_analyst", permissions=(ROW_PERMISSION,)
    )
    viewer_email, viewer_id = add_staff(admin, headers, own, "viewer")
    login(analyst, origin, own, email=analyst_email)
    login(viewer, origin, own, email=viewer_email)
    hidden_branch = uuid4()
    with tenant_transaction(owner, own.id) as connection:
        connection.execute(
            text(
                "INSERT INTO app.branches(id,organization_id,branch_code,name,status) "
                "VALUES(:id,:org,'18','Synthetic hidden preview branch','active')"
            ),
            {"id": hidden_branch, "org": own.id},
        )
    payload = b"application\nSYNTHETIC-HIDDEN-VALUE\n"
    visible = upload_original(admin, headers, own, b"application\nvisible\n")
    same_branch = upload_original(admin, headers, own, payload)
    hidden = upload_original(admin, headers, own, payload, branch=hidden_branch)
    external = upload_original(other_admin, other_headers, foreign, payload)
    wrong_version = visible | {"dataset_version_id": same_branch["dataset_version_id"]}

    assert_error(preview(anonymous, visible), 401, "UNAUTHENTICATED")
    assert anonymous.post(preview_path(visible)).status_code == 404
    assert_error(
        analyst.get(preview_path(visible), params={"delimiter": "comma"}), 422, "VALIDATION_ERROR"
    )
    assert_error(
        analyst.get(
            preview_path(visible), params={"dataset_version_id": visible["dataset_version_id"]}
        ),
        422,
        "VALIDATION_ERROR",
    )
    assert_error(preview(analyst, visible, "pipe"), 422, "VALIDATION_ERROR")
    valid_params = [("dataset_version_id", visible["dataset_version_id"]), ("delimiter", "comma")]
    for extra in (("delimiter", "tab"), ("unknown", "SYNTHETIC-UNEXPECTED-VALUE")):
        response = analyst.get(preview_path(visible), params=[*valid_params, extra])
        assert_error(response, 400, "BAD_REQUEST")
        assert "SYNTHETIC-UNEXPECTED-VALUE" not in response.text
    forbidden = preview(viewer, visible)
    assert_error(forbidden, 403, "FORBIDDEN")
    denied_actors = {UUID(forbidden.headers["x-request-id"]): viewer_id}
    for target in (hidden, external, wrong_version):
        response = preview(analyst, target)
        assert_error(response, 404, "NOT_FOUND")
        assert "SYNTHETIC-HIDDEN-VALUE" not in response.text
        denied_actors[UUID(response.headers["x-request-id"])] = analyst_id
    denials = audit_for_requests(owner, own, denied_actors)
    assert {event["request_id"] for event in denials} == denied_actors.keys()
    assert len(denials) == len(denied_actors)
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


def test_preview_rejects_malformed_tail_and_enforces_file_structure_limits(
    live_upload, direct_clients
):
    owner, _, _, bank, _ = live_upload
    own = bank()
    admin = direct_clients()
    headers = login(admin, DIRECT_ORIGIN, own)
    wide_header = ",".join(f"column_{index}" for index in range(65)).encode()
    malformed = b"application,note\n" + b"A,ok\n" * 21 + b'B,"SYNTHETIC-UNTERMINATED'
    cases = (
        (malformed, "INVALID_CSV", 23),
        (wide_header + b"\n", "CSV_LIMIT_EXCEEDED", 1),
        (b"application\n" + b"A\n" * 100_001, "CSV_LIMIT_EXCEEDED", 100_002),
    )
    for payload, code, logical_row in cases:
        version = upload_original(admin, headers, own, payload)
        response = preview(admin, version)
        assert_error(response, 422, code)
        assert response.json()["details"] == [f"row:{logical_row}"]
        assert "SYNTHETIC-UNTERMINATED" not in response.text
        assert not audit_for_requests(owner, own, (UUID(response.headers["x-request-id"]),))


def test_preview_fails_closed_on_storage_or_audit_errors(live_upload):
    owner, store, origin, bank, client = live_upload
    own = bank()
    admin = client()
    headers = login(admin, origin, own)
    email, _ = add_staff(admin, headers, own, "bank_analyst", permissions=(ROW_PERMISSION,))
    analyst = client()
    login(analyst, origin, own, email=email)
    payload = b"application\nSYNTHETIC-ORIGINAL\n"
    version = upload_original(admin, headers, own, payload)
    (stored,) = rows(owner, own, "dataset_versions")
    key = ObjectKey(stored["storage_key"])

    store.delete(key)
    missing = preview(analyst, version)
    assert_error(missing, 503, "PREVIEW_UNAVAILABLE")
    for replacement, content_type in (
        (b"application\nSYNTHETIC-MODIFIED\n", "text/csv"),
        (payload + b"EXTRA\n", "text/csv"),
        (payload, "application/pdf"),
    ):
        store.put(key, BytesIO(replacement), content_type=content_type)
        response = preview(analyst, version)
        assert_error(response, 409, "DATASET_SOURCE_MISMATCH")
        assert key.value not in response.text and "SYNTHETIC-" not in response.text
        assert not audit_for_requests(owner, own, (UUID(response.headers["x-request-id"]),))
        store.delete(key)

    store.put(key, BytesIO(payload), content_type="text/csv")
    with audit_fault(owner, own, action="dataset.preview"):
        failed_audit = preview(analyst, version)
        assert_error(failed_audit, 503, "PREVIEW_UNAVAILABLE")
        assert "SYNTHETIC-ORIGINAL" not in failed_audit.text
    assert not audit_for_requests(owner, own, (UUID(failed_audit.headers["x-request-id"]),))
    assert_preview(
        preview(analyst, version),
        version,
        "comma",
        ["application"],
        1,
        [["SYNTHETIC-ORIGINAL"]],
    )
    assert rows(owner, own, "dataset_versions") == [stored]
