"""Real release validation, independent synthetic controls, and protected history."""

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date
from io import BytesIO
from pathlib import Path
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from alembic import command as migrations
from alembic.config import Config
from app.db.tenant import tenant_transaction
from app.modules.datasets.coverage_control import register_control
from app.modules.datasets.release_validation_models import CoverageControl
from app.modules.datasets.release_validation_schemas import CoverageControlInput
from app.storage.adapter import ObjectKey
from dataset_mapping_http import (
    CSV_BODY,
    CSV_HEADER,
    DIRECT_ORIGIN,
    _reference_file,
    _staged_original,
    upload_source,
)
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
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

# Fixed independently computed fingerprints of the explicit synthetic oracle rows.
EXPECTED = {
    "applications": {
        "row_count": 1,
        "sha256": "91c902503e9240cdc425ecf354cc369ce09dd0209576f6739cd273df2dc33733",
    },
    "loans": {
        "row_count": 1,
        "sha256": "e19699e6db73df3fce77e2c10a6a5ce3251fb185859262f03bf6fc2eb4c981a5",
    },
    "disbursements": {
        "row_count": 1,
        "sha256": "486e4f4e04d1e21407b9edc526e415522b4a9475b0f3547773ed666ab81f3c63",
    },
}


def control_for(owner, bank, **changes):
    control = CoverageControlInput(
        control_id=uuid4(),
        reference="synthetic-october-v1",
        coverage_start=date(2026, 10, 1),
        as_of=date(2026, 10, 31),
        profile="disbursement-release-v1",
        **EXPECTED,
    ).model_copy(update=changes)
    assert register_control(owner, bank.id, bank.branch, control) == control.control_id
    return control


def release_inputs(client, headers, bank, *, payload=CSV_HEADER + CSV_BODY, loans=None):
    original, import_id = _staged_original(client, headers, bank, payload)
    return {
        "branch_id": str(bank.branch),
        "coverage_start": "2026-10-01",
        "as_of": "2026-10-31",
        "disbursement_import_id": import_id,
        "applications": _reference_file(
            client, headers, bank, "applications", b"application_key\nA-001\n"
        ),
        "loans": _reference_file(
            client, headers, bank, "loans", loans or b"loan_key,application_key\nL-001,A-001\n"
        ),
    }, original


def draft(client, headers, body):
    response = client.post(
        "/api/v1/data-releases",
        headers=headers | {"Idempotency-Key": str(uuid4())},
        json=body,
    )
    assert response.status_code == 201
    return response.json()["release_id"]


def paths(release_id):
    root = f"/api/v1/data-releases/{release_id}"
    return root + "/validate", root + "/validation"


def test_validation_persists_once_with_atomic_audit_and_private_scope(live_upload, direct_clients):
    owner, _, origin, bank, edge = live_upload
    own, foreign = bank(), bank()
    admin, second, viewer, outsider = (direct_clients() for _ in range(4))
    headers = login(admin, DIRECT_ORIGIN, own)
    viewer_email, _ = add_staff(admin, headers, own, "viewer")
    login(viewer, DIRECT_ORIGIN, own, email=viewer_email)
    login(outsider, DIRECT_ORIGIN, foreign)
    second_headers = login(second, DIRECT_ORIGIN, own)
    hidden_branch = uuid4()
    with tenant_transaction(owner, own.id) as connection:
        connection.execute(
            text(
                "INSERT INTO app.branches(id,organization_id,branch_code,name,status) "
                "VALUES(:id,:org,'18','Synthetic hidden validation branch','active')"
            ),
            {"id": hidden_branch, "org": own.id},
        )
    scoped = direct_clients()
    scoped_email, _ = add_staff(
        admin,
        headers,
        replace(own, branch=hidden_branch),
        "bank_analyst",
        email="hidden-release-scope@example.com",
    )
    scoped_headers = login(scoped, DIRECT_ORIGIN, own, email=scoped_email)
    control = control_for(owner, own)
    assert register_control(owner, own.id, own.branch, control) == control.control_id
    with pytest.raises(ValueError):
        register_control(
            owner, own.id, own.branch, control.model_copy(update={"reference": "changed"})
        )
    inputs, original = release_inputs(admin, headers, own)
    release_id = draft(admin, headers, inputs)
    write, read = paths(release_id)
    command = {"control_id": str(control.control_id)}
    assert_error(admin.get(read), 404, "NOT_FOUND")
    assert_error(
        edge().post(write, headers={"Origin": origin}, json=command), 401, "UNAUTHENTICATED"
    )
    assert_error(admin.post(write, json=command), 403, "FORBIDDEN")
    assert_error(viewer.get(read), 403, "FORBIDDEN")
    assert_error(outsider.get(read), 404, "NOT_FOUND")
    assert_error(scoped.get(read), 404, "NOT_FOUND")
    assert_error(scoped.post(write, headers=scoped_headers, json=command), 404, "NOT_FOUND")
    foreign_control = control_for(owner, foreign)
    assert_error(
        admin.post(write, headers=headers, json={"control_id": str(foreign_control.control_id)}),
        404,
        "NOT_FOUND",
    )
    assert_error(
        admin.post(
            write,
            headers=headers,
            json={"control_id": str(control.control_id), "expected": EXPECTED},
        ),
        422,
        "VALIDATION_ERROR",
    )
    with audit_fault(owner, own, action="release.validate"):
        assert_error(admin.post(write, headers=headers, json=command), 503, "RELEASE_UNAVAILABLE")
    assert_error(admin.get(read), 404, "NOT_FOUND")

    barrier = Barrier(2)

    def run(args):
        client, csrf = args
        barrier.wait(timeout=10)
        return client.post(write, headers=csrf, json=command)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second_result = pool.map(run, ((admin, headers), (second, second_headers)))
    assert first.status_code == second_result.status_code == 200
    report = first.json()
    assert second_result.json() == report
    assert report["state"] == "validated" and report["error_count"] == 0
    assert report["errors"] == [] and report["rules_version"] == 1
    assert (
        report["release"]["disbursements"]["dataset_version_id"] == original["dataset_version_id"]
    )
    assert report["release"]["applications"] == inputs["applications"]
    assert first.headers["cache-control"] == "no-store"
    assert admin.get(read).json() == report
    assert admin.post(write, headers=headers, json=command).json() == report
    (event,) = audit_for_requests(
        owner, own, tuple(UUID(r.headers["x-request-id"]) for r in (first, second_result))
    )
    assert (
        event["action"] == "release.validate"
        and str(event["resource_id"]) == report["validation_id"]
    )
    assert_error(admin.post(write, headers=headers, json={}), 409, "RELEASE_VALIDATION_CONFLICT")
    for value in ("SYNTHETIC-PRIVATE-ROW", "A-001", "L-001", "storage_key", "expected"):
        assert value not in first.text
    runtime = admin.app.state.auth_resources.engine
    statement = text("SELECT id FROM app.release_validations WHERE release_id=:id")
    with runtime.connect() as connection:
        assert connection.scalar(statement, {"id": UUID(release_id)}) is None
    with tenant_transaction(runtime, foreign.id) as connection:
        assert connection.scalar(statement, {"id": UUID(release_id)}) is None
    with tenant_transaction(runtime, own.id) as connection:
        assert (
            str(connection.scalar(statement, {"id": UUID(release_id)})) == report["validation_id"]
        )
        with pytest.raises(DBAPIError) as denied, connection.begin_nested():
            connection.execute(
                CoverageControl.__table__.insert(),
                {"organization_id": own.id, "id": uuid4()},
            )
        assert denied.value.orig.sqlstate == "42501"


def test_unconfirmed_and_incomplete_population_cannot_validate(live_upload, direct_clients):
    owner, _, _, bank, _ = live_upload
    own = bank()
    client = direct_clients()
    headers = login(client, DIRECT_ORIGIN, own)
    body, _ = release_inputs(client, headers, own)

    def validate(control_id, **changes):
        write, _ = paths(draft(client, headers, body | changes))
        result = client.post(write, headers=headers, json={"control_id": control_id})
        assert result.status_code == 200
        return result.json()

    missing = validate(None)
    assert missing["state"] == "rejected"
    assert missing["errors"] == [
        {"source": "release", "row": None, "field": None, "code": "COVERAGE_UNCONFIRMED"}
    ]
    control = control_for(owner, own)
    dates = validate(str(control.control_id), coverage_start="2026-10-02")
    assert {issue["code"] for issue in dates["errors"]} == {
        "COVERAGE_PERIOD_MISMATCH",
        "OUTSIDE_COVERAGE",
    }
    # Same row count and date bounds, different expected content.
    wrong = control_for(
        owner,
        own,
        disbursements=control.disbursements.model_copy(update={"sha256": "0" * 64}),
    )
    mismatch = validate(str(wrong.control_id))
    assert mismatch["state"] == "rejected"
    assert mismatch["errors"] == [
        {
            "source": "disbursements",
            "row": None,
            "field": None,
            "code": "COVERAGE_POPULATION_MISMATCH",
        }
    ]
    later = upload_source(
        client, headers, own, kind="applications", payload=b"application_key\nA-002\n"
    )
    newer = validate(
        str(control.control_id),
        applications={
            "dataset_version_id": later["dataset_version_id"],
            "delimiter": "comma",
        },
    )
    assert newer["state"] == "rejected"
    assert "APPLICATION_NOT_FOUND" in {error["code"] for error in newer["errors"]}

    # Both boundary days are present, while the independent oracle also expects a middle event.
    second = CSV_BODY.replace(b"SYNTHETIC-PRIVATE-ROW", b"SYNTHETIC-PRIVATE-ROW-2").replace(
        b"2026-10-01T09:15:00", b"2026-10-31T23:59:59"
    )
    body, _ = release_inputs(client, headers, own, payload=CSV_HEADER + CSV_BODY + second)
    complete = control_for(
        owner,
        own,
        disbursements=control.disbursements.model_copy(
            update={
                "row_count": 2,
                "sha256": "8899b19c9827c95c6b14c133d331566eba56e65c41142c9dd480732b8e5fe6cf",
            }
        ),
    )
    assert validate(str(complete.control_id))["state"] == "validated"
    missing_middle = control_for(
        owner,
        own,
        disbursements=control.disbursements.model_copy(
            update={
                "row_count": 3,
                "sha256": "fa0cf9214dfca4cf40dbf547264a331767128dbca6abc6792cc28bd61716d885",
            }
        ),
    )
    incomplete = validate(str(missing_middle.control_id))
    assert incomplete["state"] == "rejected"
    assert incomplete["errors"] == [
        {
            "source": "disbursements",
            "row": None,
            "field": None,
            "code": "COVERAGE_POPULATION_MISMATCH",
        }
    ]


def test_validation_detects_source_tampering_and_counts_late_link_errors(
    live_upload, direct_clients
):
    owner, store, _, bank, _ = live_upload
    own = bank()
    client = direct_clients()
    headers = login(client, DIRECT_ORIGIN, own)
    control = control_for(owner, own)
    body, _ = release_inputs(client, headers, own)
    stored = next(
        row
        for row in rows(owner, own, "dataset_versions")
        if str(row["id"]) == body["loans"]["dataset_version_id"]
    )
    key = ObjectKey(stored["storage_key"])
    store.delete(key)
    write, read = paths(draft(client, headers, body))
    assert_error(client.post(write, headers=headers, json={}), 503, "SOURCE_UNAVAILABLE")
    assert_error(client.get(read), 404, "NOT_FOUND")
    store.put(key, BytesIO(b"loan_key,application_key\nL-001,A-002\n"), content_type="text/csv")
    result = client.post(write, headers=headers, json={"control_id": str(control.control_id)})
    assert result.status_code == 200
    assert result.json()["state"] == "rejected"
    assert any(issue["code"] == "SOURCE_INTEGRITY_MISMATCH" for issue in result.json()["errors"])

    data = b"".join(
        CSV_BODY.replace(b"SYNTHETIC-PRIVATE-ROW", f"event-{i}".encode()) for i in range(1002)
    )
    late_body, _ = release_inputs(
        client,
        headers,
        own,
        payload=CSV_HEADER + data,
        loans=b"loan_key,application_key\nL-001,A-002\n",
    )
    write, _ = paths(draft(client, headers, late_body))
    result = client.post(write, headers=headers, json={})
    assert result.status_code == 200
    report = result.json()
    assert (report["state"], report["error_count"], len(report["errors"])) == (
        "rejected",
        1004,
        1000,
    )
    assert report["errors"][0]["code"] == "APPLICATION_NOT_FOUND"
    assert report["errors"][-1]["row"] == 1000


def test_validation_reauthorizes_after_file_read(live_upload, direct_clients, monkeypatch):
    owner, _, _, bank, _ = live_upload
    own = bank()
    client = direct_clients()
    headers = login(client, DIRECT_ORIGIN, own)
    body, _ = release_inputs(client, headers, own)
    write, read = paths(draft(client, headers, body))
    store = client.app.state.health_resources.storage
    original_get = store.get
    changed = []

    def deactivate_then_read(key, destination, *, deadline=None):
        if not changed:
            with tenant_transaction(owner, own.id) as connection:
                connection.execute(
                    text("UPDATE app.users SET status='inactive' WHERE organization_id=:org"),
                    {"org": own.id},
                )
            changed.append(True)
        return original_get(key, destination, deadline=deadline)

    monkeypatch.setattr(store, "get", deactivate_then_read)
    response = client.post(write, headers=headers, json={})
    assert_error(response, 401, "UNAUTHENTICATED")
    with tenant_transaction(owner, own.id) as connection:
        assert connection.scalar(text("SELECT count(*) FROM app.release_validations")) == 0


def test_control_cli_is_bounded_and_idempotent(live_upload):
    owner, _, _, bank, _ = live_upload
    own = bank()
    control = CoverageControlInput(
        control_id=uuid4(),
        reference="synthetic-cli-v1",
        profile="disbursement-release-v1",
        coverage_start=date(2026, 10, 1),
        as_of=date(2026, 10, 31),
        **EXPECTED,
    )
    command = [
        sys.executable,
        "-m",
        "app.modules.datasets.coverage_control",
        "--organization",
        str(own.id),
        "--branch",
        str(own.branch),
    ]
    for payload, code in (
        (control.model_dump_json(), 0),
        (control.model_dump_json(), 0),
        ("X" * 8193, 1),
    ):
        result = subprocess.run(command, input=payload, text=True, capture_output=True, timeout=20)
        assert result.returncode == code
        assert "91c902" not in result.stdout + result.stderr
        if code == 0:
            assert json.loads(result.stdout) == {"control_id": str(control.control_id)}
    with tenant_transaction(owner, own.id) as connection:
        assert connection.scalar(select(CoverageControl.id)) == control.control_id
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    with pytest.raises(DBAPIError) as protected:
        migrations.downgrade(config, "0017")
    assert protected.value.orig.sqlstate == "55000"
    with owner.connect() as connection:
        assert (
            connection.scalar(text("SELECT version_num FROM migration.alembic_version")) == "0019"
        )
