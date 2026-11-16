"""Mapping revisions through HTTP, PostgreSQL, and the verified CSV source in S3."""

import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO
from ipaddress import IPv6Address
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from app.core.config import Settings
from app.db.tenant import tenant_transaction
from app.main import create_app
from app.modules.datasets.dataset_source import DatasetSourceError, DatasetSourceRef
from app.modules.datasets.disbursement_rows import DisbursementValueError
from app.modules.datasets.mapping_apply import apply_disbursement_mapping
from app.storage.adapter import ObjectKey
from dataset_upload_http import (
    add_staff,
    assert_blob,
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
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

DIRECT_ORIGIN = "https://mapping-test.example"
SOURCE_COLUMNS = (
    ("Событие", "event_key"),
    ("Договор", "loan_key"),
    ("Заявка", "application_key"),
    ("Время", "disbursement_at"),
    ("Сумма", "amount"),
    ("Валюта", "currency"),
    ("Статус", "status"),
)
CSV_HEADER = (";".join(source for source, _ in SOURCE_COLUMNS) + "\n").encode()
PRIVATE_VALUE = "SYNTHETIC-PRIVATE-ROW"
CSV_BODY = (f"{PRIVATE_VALUE};L-001;A-001;2026-10-01T09:15:00;2500,00;KZT;posted\n").encode()
MAPPING_CSV = CSV_HEADER + CSV_BODY
DEFAULT_TRANSFORMS = {
    "trim": False,
    "decimal_separator": None,
    "datetime_format": None,
    "source_timezone": None,
}
FIELD_RULES = {
    "amount": {"decimal_separator": ","},
    "disbursement_at": {"datetime_format": "iso_local", "source_timezone": "Asia/Almaty"},
}


@pytest.fixture
def direct_clients():
    settings = Settings(
        environment="test",
        auth_public_origin=DIRECT_ORIGIN,
        auth_insecure_local=False,
        auth_edge_peer=None,
    )
    with ExitStack() as stack:

        def new_client():
            # Each app has its own file slot and IPv6 admission budget, with real PG and S3.
            peer = str(
                IPv6Address(int(IPv6Address("2001:db8::")) | (uuid4().int & ((1 << 96) - 1)))
            )
            return stack.enter_context(
                TestClient(create_app(settings), base_url=DIRECT_ORIGIN, client=(peer, 50000))
            )

        yield new_client


def upload_source(client, headers, bank, *, branch=None, payload=MAPPING_CSV, kind="disbursements"):
    return successful_upload(
        upload(
            client,
            headers,
            branch=bank.branch if branch is None else branch,
            key=str(uuid4()),
            payload=payload,
            kind=kind,
        ),
        payload,
        1,
    )


def mapping_path(original):
    return f"/api/v1/datasets/{original['dataset_id']}/mapping"


def mapping_request(original, expected=None):
    return {
        "dataset_version_id": original["dataset_version_id"],
        "expected_mapping_version": expected,
        "delimiter": "semicolon",
        "columns": [
            {"source_column": source, "target_field": target} | FIELD_RULES.get(target, {})
            for source, target in SOURCE_COLUMNS
        ],
    }


def with_column(request, field, **changes):
    return request | {
        "columns": [
            column | changes if column["target_field"] == field else column
            for column in request["columns"]
        ]
    }


def save_mapping(client, headers, original, request):
    return client.put(mapping_path(original), headers=headers, json=request)


def read_mapping(client, original, mapping_version):
    return client.get(
        mapping_path(original),
        params={
            "dataset_version_id": original["dataset_version_id"],
            "mapping_version": mapping_version,
        },
    )


def assert_mapping(response, original, ordinal, request):
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert re.fullmatch("[0-9a-f]{64}", data["checksum"])
    assert data == {
        "dataset_id": original["dataset_id"],
        "dataset_version_id": original["dataset_version_id"],
        "mapping_id": str(UUID(data["mapping_id"])),
        "mapping_version": ordinal,
        "schema_version": 1,
        "checksum": data["checksum"],
        "delimiter": request["delimiter"],
        "columns": sorted(
            [DEFAULT_TRANSFORMS | column for column in request["columns"]],
            key=lambda column: column["target_field"],
        ),
    }
    assert PRIVATE_VALUE not in response.text
    return data


def mapping_count(owner, bank):
    with tenant_transaction(owner, bank.id) as connection:
        return connection.scalar(
            text("SELECT count(*) FROM app.dataset_mappings WHERE organization_id=:org"),
            {"org": bank.id},
        )


def test_mapping_revisions_are_immutable_and_retry_the_same_predecessor(
    live_upload, direct_clients
):
    owner, store, _, bank, _ = live_upload
    own = bank()
    admin = direct_clients()
    headers = login(admin, DIRECT_ORIGIN, own)
    original = upload_source(admin, headers, own)
    versions = rows(owner, own, "dataset_versions")
    (source,) = versions
    (dataset,) = rows(owner, own, "datasets")
    key = ObjectKey(source["storage_key"])
    first_request = mapping_request(original)
    assert_error(read_mapping(admin, original, 1), 404, "NOT_FOUND")

    first_response = save_mapping(admin, headers, original, first_request)
    first = assert_mapping(first_response, original, 1, first_request)
    first_reordered = first_request | {"columns": first_request["columns"][::-1]}
    first_replay = save_mapping(admin, headers, original, first_reordered)
    assert assert_mapping(first_replay, original, 1, first_request) == first
    noop = save_mapping(admin, headers, original, first_request | {"expected_mapping_version": 1})
    assert assert_mapping(noop, original, 1, first_request) == first

    second_request = with_column(
        first_request | {"expected_mapping_version": 1},
        "disbursement_at",
        datetime_format="iso_local",
        source_timezone="UTC",
    )
    second_response = save_mapping(admin, headers, original, second_request)
    second = assert_mapping(second_response, original, 2, second_request)
    assert second["mapping_id"] != first["mapping_id"]
    assert second["checksum"] != first["checksum"]
    historical_replay = save_mapping(admin, headers, original, first_request)
    assert assert_mapping(historical_replay, original, 1, first_request) == first
    stale = save_mapping(
        admin, headers, original, with_column(second_request, "amount", decimal_separator=".")
    )
    assert_error(stale, 409, "MAPPING_VERSION_CONFLICT")

    next_request = second_request | {"expected_mapping_version": 2}
    racers = (direct_clients(), direct_clients())
    for racer in racers:
        racer.cookies.update(admin.cookies)
    contenders = (
        with_column(next_request, "currency", trim=True),
        with_column(next_request, "status", trim=True),
    )
    barrier = Barrier(2, timeout=5)

    def race(index):
        barrier.wait()
        return save_mapping(racers[index], headers, original, contenders[index])

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = tuple(pool.map(race, (0, 1)))
    (winner,) = [index for index, response in enumerate(responses) if response.status_code == 200]
    third_response = responses[winner]
    third_request = contenders[winner]
    third = assert_mapping(third_response, original, 3, third_request)
    rejected = responses[1 - winner]
    assert_error(rejected, 409, "MAPPING_VERSION_CONFLICT")
    assert mapping_count(owner, own) == 3

    assert_blob(store, key, MAPPING_CSV)
    store.delete(key)
    try:
        for ordinal, saved, config in (
            (1, first, first_request),
            (2, second, second_request),
            (3, third, third_request),
        ):
            assert (
                assert_mapping(read_mapping(admin, original, ordinal), original, ordinal, config)
                == saved
            )
        assert_error(read_mapping(admin, original, 4), 404, "NOT_FOUND")
    finally:
        store.put(key, BytesIO(MAPPING_CSV), content_type="text/csv")
    assert rows(owner, own, "dataset_versions") == versions

    writes = {
        UUID(response.headers["x-request-id"]): UUID(saved["mapping_id"])
        for response, saved in (
            (first_response, first),
            (second_response, second),
            (third_response, third),
        )
    }
    events = audit_for_requests(owner, own, writes)
    assert len(events) == 3
    assert {event["request_id"] for event in events} == writes.keys()
    for event in events:
        assert dict(event) == {
            "organization_id": own.id,
            "actor_kind": "user",
            "actor_id": dataset["uploaded_by"],
            "branch_id": own.branch,
            "action": "dataset.map",
            "resource_type": "dataset_mapping",
            "resource_id": writes[event["request_id"]],
            "outcome": "succeeded",
            "request_id": event["request_id"],
            "metadata": {"changed_fields": []},
        }
    replays = tuple(
        UUID(response.headers["x-request-id"])
        for response in (first_replay, noop, historical_replay, stale, rejected)
    )
    assert not audit_for_requests(owner, own, replays)


def test_mapping_rejects_invalid_configs_sources_and_failed_audit(live_upload, direct_clients):
    owner, store, _, bank, _ = live_upload
    own = bank()
    admin = direct_clients()
    headers = login(admin, DIRECT_ORIGIN, own)
    original = upload_source(admin, headers, own)
    (source,) = rows(owner, own, "dataset_versions")
    key = ObjectKey(source["storage_key"])
    request = mapping_request(original)
    invalid_configs = (
        {key: value for key, value in request.items() if key != "expected_mapping_version"},
        request | {"expected_mapping_version": 0},
        request | {"expected_mapping_version": True},
        request | {"columns": request["columns"][:-1]},
        request | {"delimiter": "pipe"},
        with_column(request, "loan_key", target_field="event_key"),
        with_column(request, "loan_key", source_column="Событие"),
        with_column(request, "status", target_field="customer_id"),
        with_column(request, "status", decimal_separator=","),
        with_column(request, "amount", decimal_separator="auto"),
        with_column(request, "amount", decimal_separator=None),
        with_column(request, "disbursement_at", datetime_format="ru_local", source_timezone=None),
        with_column(
            request, "disbursement_at", datetime_format="iso8601_offset", source_timezone="UTC"
        ),
        with_column(
            request, "disbursement_at", datetime_format="iso_local", source_timezone="Etc/GMT-9"
        ),
        with_column(request, "amount", expression="select 1"),
    )
    for invalid in invalid_configs:
        response = save_mapping(admin, headers, original, invalid)
        assert_error(response, 422, "VALIDATION_ERROR")
        assert PRIVATE_VALUE not in response.text and "select 1" not in response.text
    missing_column = save_mapping(
        admin, headers, original, with_column(request, "amount", source_column="Отсутствует")
    )
    assert_error(missing_column, 422, "MAPPING_SOURCE_COLUMN_MISSING")
    invalid_original = upload_source(
        admin, headers, own, payload=CSV_HEADER + CSV_BODY * 21 + b'A;"UNTERMINATED-PRIVATE'
    )
    response = save_mapping(admin, headers, invalid_original, mapping_request(invalid_original))
    assert_error(response, 422, "INVALID_CSV")
    assert "UNTERMINATED-PRIVATE" not in response.text
    unsupported = upload_source(admin, headers, own, kind="applications")
    response = save_mapping(admin, headers, unsupported, mapping_request(unsupported))
    assert_error(response, 422, "UNSUPPORTED_MAPPING_SCHEMA")

    store.delete(key)
    unavailable = save_mapping(admin, headers, original, request)
    assert_error(unavailable, 503, "MAPPING_UNAVAILABLE")
    store.put(key, BytesIO(MAPPING_CSV.replace(b"2500,00", b"1000,00")), content_type="text/csv")
    mismatch = save_mapping(admin, headers, original, request)
    assert_error(mismatch, 409, "DATASET_SOURCE_MISMATCH")
    assert PRIVATE_VALUE not in mismatch.text and key.value not in mismatch.text
    store.delete(key)
    store.put(key, BytesIO(MAPPING_CSV), content_type="text/csv")
    assert mapping_count(owner, own) == 0

    with audit_fault(owner, own, action="dataset.map"):
        failed_audit = save_mapping(admin, headers, original, request)
        assert_error(failed_audit, 503, "MAPPING_UNAVAILABLE")
    assert_error(read_mapping(admin, original, 1), 404, "NOT_FOUND")
    assert mapping_count(owner, own) == 0
    assert not audit_for_requests(owner, own, (UUID(failed_audit.headers["x-request-id"]),))
    success = save_mapping(admin, headers, original, request)
    assert_mapping(success, original, 1, request)
    assert mapping_count(owner, own) == 1
    assert source in rows(owner, own, "dataset_versions")
    assert_blob(store, key, MAPPING_CSV)


def test_mapping_enforces_exact_scope_and_csrf_without_requiring_row_access(
    live_upload, direct_clients
):
    owner, _, origin, bank, client = live_upload
    own, foreign = bank(), bank()
    admin, analyst, anonymous = (client() for _ in range(3))
    headers = login(admin, origin, own)
    analyst_email, analyst_id = add_staff(admin, headers, own, "bank_analyst")
    viewer_email, viewer_id = add_staff(admin, headers, own, "viewer")
    analyst_headers = login(analyst, origin, own, email=analyst_email)
    hidden_branch = uuid4()
    with tenant_transaction(owner, own.id) as connection:
        connection.execute(
            text(
                "INSERT INTO app.branches(id,organization_id,branch_code,name,status) "
                "VALUES(:id,:org,'18','Synthetic hidden mapping branch','active')"
            ),
            {"id": hidden_branch, "org": own.id},
        )
    visible = upload_source(admin, headers, own)
    hidden = upload_source(admin, headers, own, branch=hidden_branch)
    wrong_parent = upload_source(admin, headers, own)
    assert_mapping(
        save_mapping(admin, headers, hidden, mapping_request(hidden)),
        hidden,
        1,
        mapping_request(hidden),
    )
    assert_mapping(
        save_mapping(admin, headers, wrong_parent, mapping_request(wrong_parent)),
        wrong_parent,
        1,
        mapping_request(wrong_parent),
    )
    assert_error(read_mapping(anonymous, visible, 1), 401, "UNAUTHENTICATED")
    assert anonymous.post(mapping_path(visible)).status_code == 404
    request = mapping_request(visible)
    for bad_headers in (
        {"Origin": origin},
        analyst_headers | {"Origin": "https://foreign.invalid"},
    ):
        assert_error(save_mapping(analyst, bad_headers, visible, request), 403, "FORBIDDEN")
    first = assert_mapping(
        save_mapping(analyst, analyst_headers, visible, request), visible, 1, request
    )
    assert assert_mapping(read_mapping(analyst, visible, 1), visible, 1, request) == first
    assert_error(
        analyst.get(
            mapping_path(visible), params={"dataset_version_id": visible["dataset_version_id"]}
        ),
        422,
        "VALIDATION_ERROR",
    )
    assert_error(
        analyst.get(mapping_path(visible), params={"mapping_version": 1}), 422, "VALIDATION_ERROR"
    )

    # The foreign and Viewer sessions use a separate test peer to stay within edge budgets.
    direct = direct_clients()
    foreign_headers = login(direct, DIRECT_ORIGIN, foreign)
    external = upload_source(direct, foreign_headers, foreign)
    external_request = mapping_request(external)
    assert_mapping(
        save_mapping(direct, foreign_headers, external, external_request),
        external,
        1,
        external_request,
    )
    viewer = direct_clients()
    viewer_headers = login(viewer, DIRECT_ORIGIN, own, email=viewer_email)
    rejected_reads = read_mapping(viewer, visible, 1)
    rejected_writes = save_mapping(viewer, viewer_headers, visible, request)
    assert_error(rejected_reads, 403, "FORBIDDEN")
    assert_error(rejected_writes, 403, "FORBIDDEN")
    denials = {
        UUID(response.headers["x-request-id"]): viewer_id
        for response in (rejected_reads, rejected_writes)
    }
    wrong_version = visible | {"dataset_version_id": wrong_parent["dataset_version_id"]}
    for target in (hidden, external, wrong_version):
        for response in (
            read_mapping(analyst, target, 1),
            save_mapping(analyst, analyst_headers, target, mapping_request(target)),
        ):
            assert_error(response, 404, "NOT_FOUND")
            assert PRIVATE_VALUE not in response.text and "Событие" not in response.text
            denials[UUID(response.headers["x-request-id"])] = analyst_id
    events = audit_for_requests(owner, own, denials)
    assert len(events) == len(denials)
    assert {event["request_id"] for event in events} == denials.keys()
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
    assert not audit_for_requests(owner, foreign, denials)


@pytest.mark.parametrize(
    ("bad_value", "code"),
    [("123,456", "INVALID_VALUE"), ("", "REQUIRED_VALUE")],
)
def test_apply_reports_late_cell_errors(live_upload, direct_clients, bad_value, code):
    _, store, _, bank, _ = live_upload
    own = bank()
    browser = direct_clients()
    headers = login(browser, DIRECT_ORIGIN, own)
    bad_row = CSV_BODY.replace(b"2500,00", bad_value.encode())
    original = upload_source(browser, headers, own, payload=CSV_HEADER + CSV_BODY * 23 + bad_row)
    request = mapping_request(original)
    assert_mapping(save_mapping(browser, headers, original, request), original, 1, request)

    with pytest.raises(DisbursementValueError) as failure:
        apply_saved_mapping(browser, store, original, 1)
    assert (failure.value.code, failure.value.row, failure.value.field_name) == (code, 25, "amount")
    assert PRIVATE_VALUE not in str(failure.value)
    if bad_value:
        assert bad_value not in str(failure.value)


def apply_saved_mapping(browser, store, original, revision):
    resources = browser.app.state.auth_resources
    return apply_disbursement_mapping(
        resources.engine,
        SecretStr(browser.cookies["__Host-finsight-access"]),
        resources.codec,
        store,
        DatasetSourceRef(
            UUID(original["dataset_id"]), UUID(original["dataset_version_id"]), uuid4()
        ),
        revision,
        browser.app.state.dataset_file_slots,
        max_rows=100_000,
        max_columns=64,
    )


def test_apply_uses_the_exact_saved_revision_and_version(live_upload, direct_clients):
    owner, store, _, bank, _ = live_upload
    own, foreign = bank(), bank()
    browser, other = direct_clients(), direct_clients()
    headers = login(browser, DIRECT_ORIGIN, own)
    login(other, DIRECT_ORIGIN, foreign)
    body = CSV_BODY.replace(PRIVATE_VALUE.encode(), f" {PRIVATE_VALUE} ".encode())
    body = body.replace(b"2500,00", b"9007199254740993,01")
    payload = CSV_HEADER + body
    original = upload_source(browser, headers, own, payload=payload)
    request = mapping_request(original)
    first = assert_mapping(save_mapping(browser, headers, original, request), original, 1, request)
    second_request = with_column(mapping_request(original, 1), "event_key", trim=True)
    second = assert_mapping(
        save_mapping(browser, headers, original, second_request), original, 2, second_request
    )
    versions = rows(owner, own, "dataset_versions")

    initial = apply_saved_mapping(browser, store, original, 1)
    changed = apply_saved_mapping(browser, store, original, 2)
    assert initial == apply_saved_mapping(browser, store, original, 1)
    assert initial.dataset_version_id == UUID(original["dataset_version_id"])
    assert initial.source_checksum == original["checksum"]
    assert (initial.mapping_id, initial.mapping_checksum) == (
        UUID(first["mapping_id"]),
        first["checksum"],
    )
    assert (changed.mapping_id, changed.mapping_checksum) == (
        UUID(second["mapping_id"]),
        second["checksum"],
    )
    (untrimmed,) = initial.rows
    (trimmed,) = changed.rows
    assert (untrimmed.event_key, trimmed.event_key) == (f" {PRIVATE_VALUE} ", PRIVATE_VALUE)
    assert trimmed.amount == Decimal("9007199254740993.01")
    assert trimmed.disbursement_at == datetime(2026, 10, 1, 4, 15, tzinfo=UTC)
    assert (trimmed.loan_key, trimmed.application_key, trimmed.currency, trimmed.status) == (
        "L-001",
        "A-001",
        "KZT",
        "posted",
    )
    for client, revision in [(browser, 3), (other, 1)]:
        with pytest.raises(DatasetSourceError, match="Resource not found") as failure:
            apply_saved_mapping(client, store, original, revision)
        assert failure.value.status == 404
    assert rows(owner, own, "dataset_versions") == versions

    (version,) = versions
    key = ObjectKey(version["storage_key"])
    store.delete(key)
    changed_payload = payload.replace(b"9007199254740993,01", b"9007199254740993,02")
    store.put(key, BytesIO(changed_payload), content_type="text/csv")
    with pytest.raises(DatasetSourceError) as failure:
        apply_saved_mapping(browser, store, original, 1)
    assert (failure.value.status, failure.value.code) == (409, "DATASET_SOURCE_MISMATCH")


def _quality_path(original, operation):
    return f"/api/v1/datasets/{original['dataset_id']}/{operation}"


def _quality_arguments(original, ordinal):
    return {"dataset_version_id": original["dataset_version_id"], "mapping_version": ordinal}


def test_quality_clean_report_is_immutable_and_scoped(live_upload, direct_clients):
    owner, _, origin, bank, edge_client = live_upload
    own, foreign = bank(), bank()
    browser, other, viewer = direct_clients(), direct_clients(), direct_clients()
    headers = login(browser, DIRECT_ORIGIN, own)
    login(other, DIRECT_ORIGIN, foreign)
    viewer_email, _ = add_staff(browser, headers, own, "viewer")
    login(viewer, DIRECT_ORIGIN, own, email=viewer_email)
    original = upload_source(browser, headers, own)
    mapping = mapping_request(original)
    saved = assert_mapping(save_mapping(browser, headers, original, mapping), original, 1, mapping)
    arguments = _quality_arguments(original, 1)
    quality = _quality_path(original, "quality")
    validate = _quality_path(original, "validate")
    assert_error(edge_client().get(quality, params=arguments), 401, "UNAUTHENTICATED")
    assert_error(browser.get(quality, params=arguments), 404, "NOT_FOUND")
    assert_error(browser.post(validate, json=arguments), 403, "FORBIDDEN")

    with audit_fault(owner, own, action="dataset.validate"):
        assert_error(
            browser.post(validate, headers=headers, json=arguments), 503, "QUALITY_UNAVAILABLE"
        )
    assert_error(browser.get(quality, params=arguments), 404, "NOT_FOUND")

    response = browser.post(validate, headers=headers, json=arguments)
    assert response.status_code == 200
    report = response.json()
    assert report == {
        "report_id": str(UUID(report["report_id"])),
        "dataset_id": original["dataset_id"],
        "dataset_version_id": original["dataset_version_id"],
        "mapping_id": saved["mapping_id"],
        "mapping_version": 1,
        "state": "validated",
        "row_count": 1,
        "error_count": 0,
        "errors": [],
        "created_at": report["created_at"],
    }
    read = browser.get(quality, params=arguments)
    assert read.headers["cache-control"] == "no-store"
    assert read.json() == report
    replay = browser.post(validate, headers=headers, json=arguments)
    assert replay.json() == report
    events = audit_for_requests(
        owner, own, tuple(UUID(r.headers["x-request-id"]) for r in (response, replay))
    )
    (event,) = events
    assert (
        event["action"] == "dataset.validate" and str(event["resource_id"]) == report["report_id"]
    )
    assert PRIVATE_VALUE not in response.text and PRIVATE_VALUE not in read.text
    engine = browser.app.state.auth_resources.engine
    report_id = UUID(report["report_id"])
    select_report = text("SELECT id FROM app.quality_reports WHERE id = :id")
    with engine.connect() as connection:
        assert connection.scalar(select_report, {"id": report_id}) is None
    with tenant_transaction(engine, foreign.id) as connection:
        assert connection.scalar(select_report, {"id": report_id}) is None
    with tenant_transaction(engine, own.id) as connection:
        assert connection.scalar(select_report, {"id": report_id}) == report_id
    assert_error(other.get(quality, params=arguments), 404, "NOT_FOUND")
    assert_error(viewer.get(quality, params=arguments), 403, "FORBIDDEN")
    assert_error(browser.get(quality, params=_quality_arguments(original, 2)), 404, "NOT_FOUND")


def test_quality_reports_invalid_values_and_duplicate_keys_after_preview(
    live_upload, direct_clients
):
    _, _, _, bank, _ = live_upload
    own = bank()
    browser = direct_clients()
    headers = login(browser, DIRECT_ORIGIN, own)
    valid = b"".join(
        CSV_BODY.replace(PRIVATE_VALUE.encode(), f"event-{i}".encode()) for i in range(25)
    )
    bad = b" event-0 ;;A-001;2026-02-30T12:00;-123,45;USD;pending\n"
    original = upload_source(browser, headers, own, payload=CSV_HEADER + valid + bad)
    mapping = with_column(mapping_request(original), "event_key", trim=True)
    assert_mapping(save_mapping(browser, headers, original, mapping), original, 1, mapping)
    arguments = _quality_arguments(original, 1)
    response = browser.post(_quality_path(original, "validate"), headers=headers, json=arguments)
    assert response.status_code == 200
    report = response.json()
    assert (report["state"], report["row_count"], report["error_count"]) == ("rejected", 26, 6)
    assert {(issue["row"], issue["field"], issue["code"]) for issue in report["errors"]} == {
        (27, "amount", "INVALID_VALUE"),
        (27, "currency", "INVALID_VALUE"),
        (27, "disbursement_at", "INVALID_VALUE"),
        (27, "event_key", "DUPLICATE_EVENT_KEY"),
        (27, "loan_key", "REQUIRED_VALUE"),
        (27, "status", "INVALID_VALUE"),
    }
    assert all(set(issue) == {"row", "field", "code"} for issue in report["errors"])
    assert all(value not in response.text for value in ("event-0", "-123,45", "USD", "pending"))
    assert_error(
        browser.post(_quality_path(original, "import"), headers=headers, json=arguments),
        409,
        "IMPORT_REQUIRES_VALIDATION",
    )


def test_quality_persists_only_the_first_thousand_issues(live_upload, direct_clients):
    _, _, _, bank, _ = live_upload
    own = bank()
    browser = direct_clients()
    headers = login(browser, DIRECT_ORIGIN, own)
    original = upload_source(browser, headers, own, payload=CSV_HEADER + CSV_BODY * 1003)
    mapping = mapping_request(original)
    assert_mapping(save_mapping(browser, headers, original, mapping), original, 1, mapping)
    arguments = _quality_arguments(original, 1)
    validated = browser.post(_quality_path(original, "validate"), headers=headers, json=arguments)
    assert validated.status_code == 200
    report = browser.get(_quality_path(original, "quality"), params=arguments).json()
    assert (report["state"], report["row_count"], report["error_count"]) == ("rejected", 1003, 1002)
    assert report["errors"] == [
        {"row": row, "field": "event_key", "code": "DUPLICATE_EVENT_KEY"} for row in range(3, 1003)
    ]
    assert PRIVATE_VALUE not in validated.text


@contextmanager
def _late_staging_fault(owner, bank):
    name = "staged_write_fault_" + uuid4().hex
    with owner.begin() as connection:
        connection.execute(
            text(
                f"CREATE FUNCTION app.{name}() RETURNS trigger LANGUAGE plpgsql AS $$ "
                "BEGIN RAISE EXCEPTION 'Synthetic staging write fault'; END $$"
            )
        )
        connection.execute(
            text(
                f"CREATE TRIGGER {name} BEFORE INSERT ON app.staged_disbursements "
                "FOR EACH ROW "
                f"WHEN (NEW.organization_id='{bank.id}'::uuid AND NEW.row_number=502) "
                f"EXECUTE FUNCTION app.{name}()"
            )
        )
    try:
        yield
    finally:
        with owner.begin() as connection:
            connection.execute(text(f"DROP TRIGGER {name} ON app.staged_disbursements"))
            connection.execute(text(f"DROP FUNCTION app.{name}()"))


def _staging_counts(owner, bank):
    with tenant_transaction(owner, bank.id) as connection:
        return tuple(
            connection.scalar(
                text(f"SELECT count(*) FROM app.{table} WHERE organization_id=:org"),
                {"org": bank.id},
            )
            for table in ("import_runs", "staged_disbursements")
        )


def test_import_stages_all_rows_once_and_rolls_back_faults(live_upload, direct_clients):
    owner, store, origin, bank, edge_client = live_upload
    own, foreign = bank(), bank()
    browser, other = direct_clients(), direct_clients()
    headers = login(browser, DIRECT_ORIGIN, own)
    other_headers = login(other, DIRECT_ORIGIN, foreign)
    body = CSV_BODY.replace(b"2500,00", b"9007199254740993,01")
    data = b"".join(
        body.replace(PRIVATE_VALUE.encode(), f"{PRIVATE_VALUE}-{index}".encode())
        for index in range(501)
    )
    original = upload_source(browser, headers, own, payload=CSV_HEADER + data)
    mapping = mapping_request(original)
    saved = assert_mapping(save_mapping(browser, headers, original, mapping), original, 1, mapping)
    arguments = _quality_arguments(original, 1)
    route = _quality_path(original, "import")

    anonymous = edge_client().post(route, json=arguments, headers={"Origin": origin})
    assert_error(anonymous, 401, "UNAUTHENTICATED")
    assert_error(browser.post(route, json=arguments), 403, "FORBIDDEN")
    assert_error(
        browser.post(route, headers=headers, json=arguments), 409, "IMPORT_REQUIRES_VALIDATION"
    )
    assert _staging_counts(owner, own) == (0, 0)
    validation = browser.post(_quality_path(original, "validate"), headers=headers, json=arguments)
    assert validation.status_code == 200 and validation.json()["state"] == "validated"
    assert_error(other.post(route, headers=other_headers, json=arguments), 404, "NOT_FOUND")

    (version,) = rows(owner, own, "dataset_versions")
    key = ObjectKey(version["storage_key"])
    store.delete(key)
    altered = (CSV_HEADER + data).replace(b"9007199254740993,01", b"9007199254740993,02")
    store.put(key, BytesIO(altered), content_type="text/csv")
    assert_error(
        browser.post(route, headers=headers, json=arguments), 409, "DATASET_SOURCE_MISMATCH"
    )
    assert _staging_counts(owner, own) == (0, 0)
    store.delete(key)
    store.put(key, BytesIO(CSV_HEADER + data), content_type="text/csv")

    with _late_staging_fault(owner, own):
        rejected = browser.post(route, headers=headers, json=arguments)
        assert_error(rejected, 503, "IMPORT_UNAVAILABLE")
    assert _staging_counts(owner, own) == (0, 0)
    with audit_fault(owner, own, action="dataset.import"):
        rejected = browser.post(route, headers=headers, json=arguments)
        assert_error(rejected, 503, "IMPORT_UNAVAILABLE")
    assert _staging_counts(owner, own) == (0, 0)

    response = browser.post(route, headers=headers, json=arguments)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    result = response.json()
    assert result == {
        "import_id": str(UUID(result["import_id"])),
        "dataset_id": original["dataset_id"],
        **arguments,
        "mapping_id": saved["mapping_id"],
        "report_id": validation.json()["report_id"],
        "row_count": 501,
        "state": "staged",
        "created_at": result["created_at"],
    }
    assert PRIVATE_VALUE not in response.text and "9007199254740993" not in response.text
    retry = browser.post(route, headers=headers, json=arguments)
    assert retry.json() == result
    assert _staging_counts(owner, own) == (1, 501)
    assert _staging_counts(owner, foreign) == (0, 0)

    with tenant_transaction(owner, own.id) as connection:
        records = connection.execute(
            text(
                "SELECT row_number, event_key, loan_key, amount, disbursement_at, currency, status "
                "FROM app.staged_disbursements WHERE organization_id=:org AND import_id=:id "
                "ORDER BY row_number"
            ),
            {"org": own.id, "id": UUID(result["import_id"])},
        ).all()
    assert [record.row_number for record in records] == list(range(2, 503))
    assert records[0] == (
        2,
        f"{PRIVATE_VALUE}-0",
        "L-001",
        Decimal("9007199254740993.01"),
        datetime(2026, 10, 1, 4, 15, tzinfo=UTC),
        "KZT",
        "posted",
    )
    event_ids = tuple(UUID(r.headers["x-request-id"]) for r in (response, retry))
    (event,) = audit_for_requests(owner, own, event_ids)
    assert event["action"] == "dataset.import" and str(event["resource_id"]) == result["import_id"]


def _staged_original(browser, headers, bank, payload=MAPPING_CSV):
    original = upload_source(browser, headers, bank, payload=payload)
    mapping = mapping_request(original)
    assert_mapping(save_mapping(browser, headers, original, mapping), original, 1, mapping)
    args = _quality_arguments(original, 1)
    validation = browser.post(_quality_path(original, "validate"), headers=headers, json=args)
    assert validation.status_code == 200 and validation.json()["state"] == "validated"
    staging = browser.post(_quality_path(original, "import"), headers=headers, json=args)
    assert staging.status_code == 200
    return original, staging.json()["import_id"]


def _reference_file(browser, headers, bank, kind, payload, *, branch=None):
    uploaded = upload_source(browser, headers, bank, kind=kind, payload=payload, branch=branch)
    return {"dataset_version_id": uploaded["dataset_version_id"], "delimiter": "comma"}


def test_reconciliation_matches_and_checks_scope_and_integrity(live_upload, direct_clients):
    owner, store, origin, bank, edge_client = live_upload
    own, foreign = bank(), bank()
    browser, other = direct_clients(), direct_clients()
    headers = login(browser, DIRECT_ORIGIN, own)
    other_headers = login(other, DIRECT_ORIGIN, foreign)
    original, import_id = _staged_original(browser, headers, own)
    application_csv = b"application_key\nA-001\nA-002\n"
    loan_csv = b"loan_key,application_key\nL-001,A-001\n"
    applications = _reference_file(browser, headers, own, "applications", application_csv)
    loans = _reference_file(browser, headers, own, "loans", loan_csv)
    command = {
        "dataset_version_id": original["dataset_version_id"],
        "import_id": import_id,
        "applications": applications,
        "loans": loans,
    }
    path = _quality_path(original, "reconcile")

    assert_error(
        edge_client().post(path, json=command, headers={"Origin": origin}), 401, "UNAUTHENTICATED"
    )
    assert_error(browser.post(path, json=command), 403, "FORBIDDEN")
    assert_error(other.post(path, headers=other_headers, json=command), 404, "NOT_FOUND")

    response = browser.post(path, headers=headers, json=command)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "dataset_id": original["dataset_id"],
        **command,
        "mapping_version": 1,
        "state": "matched",
        "disbursement_count": 1,
        "error_count": 0,
        "errors": [],
    }
    assert browser.post(path, headers=headers, json=command).json() == response.json()
    assert all(value not in response.text for value in (PRIVATE_VALUE, "A-001", "L-001"))
    assert _staging_counts(owner, own) == (1, 1)

    alternate_branch = uuid4()
    with tenant_transaction(owner, own.id) as connection:
        connection.execute(
            text(
                "INSERT INTO app.branches(id,organization_id,branch_code,name,status) "
                "VALUES(:id,:org,'18','Synthetic reconciliation branch','active')"
            ),
            {"id": alternate_branch, "org": own.id},
        )
    inaccessible = [
        _reference_file(other, other_headers, foreign, "applications", application_csv),
        _reference_file(
            browser, headers, own, "applications", application_csv, branch=alternate_branch
        ),
    ]
    for reference in inaccessible:
        denied = browser.post(path, headers=headers, json=command | {"applications": reference})
        assert_error(denied, 404, "NOT_FOUND")
        assert denied.json()["details"] == []

    engine = browser.app.state.auth_resources.engine
    statement = text("SELECT row_number FROM app.staged_disbursements WHERE import_id=:id")
    parameters = {"id": UUID(import_id)}
    with engine.connect() as connection:
        assert connection.scalar(statement, parameters) is None
    with tenant_transaction(engine, foreign.id) as connection:
        assert connection.scalar(statement, parameters) is None
    with tenant_transaction(engine, own.id) as connection:
        assert connection.scalar(statement, parameters) == 2

    stored = next(
        item
        for item in rows(owner, own, "dataset_versions")
        if str(item["id"]) == loans["dataset_version_id"]
    )
    key = ObjectKey(stored["storage_key"])
    store.delete(key)
    store.put(key, BytesIO(loan_csv.replace(b"A-001", b"A-002")), content_type="text/csv")
    mismatch = browser.post(path, headers=headers, json=command)
    assert_error(mismatch, 409, "DATASET_SOURCE_MISMATCH")
    assert mismatch.json()["details"] == ["source:loans"]


def test_reconciliation_counts_all_findings_without_exposing_values(live_upload, direct_clients):
    _, _, _, bank, _ = live_upload
    own = bank()
    browser = direct_clients()
    headers = login(browser, DIRECT_ORIGIN, own)
    data = b"".join(
        CSV_BODY.replace(PRIVATE_VALUE.encode(), f"{PRIVATE_VALUE}-{index}".encode())
        for index in range(1002)
    )
    original, import_id = _staged_original(browser, headers, own, CSV_HEADER + data)
    applications = _reference_file(
        browser, headers, own, "applications", b"application_key\nA-002\n"
    )
    path = _quality_path(original, "reconcile")
    for loan_csv, code, field in (
        (
            b"loan_key,application_key\nL-001,A-002\nL-002,A-003\n",
            "LOAN_APPLICATION_MISMATCH",
            "application_key",
        ),
        (b"loan_key,application_key\nL-002,A-003\n", "LOAN_NOT_FOUND", "loan_key"),
    ):
        loans = _reference_file(browser, headers, own, "loans", loan_csv)
        command = {
            "dataset_version_id": original["dataset_version_id"],
            "import_id": import_id,
            "applications": applications,
            "loans": loans,
        }
        result = browser.post(path, headers=headers, json=command)
        assert result.status_code == 200
        report = result.json()
        assert (report["state"], report["disbursement_count"], report["error_count"]) == (
            "rejected",
            1002,
            2005,
        )
        assert len(report["errors"]) == 1000
        assert report["errors"][:3] == [
            {
                "source": "loans",
                "row": 3 if code == "LOAN_APPLICATION_MISMATCH" else 2,
                "field": "application_key",
                "code": "APPLICATION_NOT_FOUND",
            },
            {
                "source": "disbursements",
                "row": 2,
                "field": "application_key",
                "code": "APPLICATION_NOT_FOUND",
            },
            {"source": "disbursements", "row": 2, "field": field, "code": code},
        ]
        assert all(value not in result.text for value in (PRIVATE_VALUE, "A-001", "L-001", "A-003"))

    duplicate = _reference_file(
        browser, headers, own, "applications", b"application_key\nA-002\nA-002\n"
    )
    rejected = browser.post(path, headers=headers, json=command | {"applications": duplicate})
    assert_error(rejected, 422, "DUPLICATE_REFERENCE_KEY")
    assert rejected.json()["details"] == ["source:applications", "row:3"]
    assert "A-002" not in rejected.text
    wrong_kind = browser.post(path, headers=headers, json=command | {"loans": applications})
    assert_error(wrong_kind, 422, "REFERENCE_SCHEMA_MISMATCH")
    assert wrong_kind.json()["details"] == ["source:loans"]


def test_release_draft_keeps_exact_inputs_and_applies_scope(live_upload, direct_clients):
    owner, _, origin, bank, edge_client = live_upload
    own, foreign = bank(), bank()
    admin, other, analyst, viewer = (direct_clients() for _ in range(4))
    headers = login(admin, DIRECT_ORIGIN, own)
    other_headers = login(other, DIRECT_ORIGIN, foreign)
    analyst_email, _ = add_staff(admin, headers, own, "bank_analyst")
    viewer_email, _ = add_staff(admin, headers, own, "viewer")
    analyst_headers = login(analyst, DIRECT_ORIGIN, own, email=analyst_email)
    login(viewer, DIRECT_ORIGIN, own, email=viewer_email)

    alternate = uuid4()
    with tenant_transaction(owner, own.id) as connection:
        connection.execute(
            text(
                "INSERT INTO app.branches(id,organization_id,branch_code,name,status) "
                "VALUES(:id,:org,'18','Synthetic release branch','active')"
            ),
            {"id": alternate, "org": own.id},
        )
    outside = direct_clients()
    scoped_email, _ = add_staff(
        admin,
        headers,
        replace(own, branch=alternate),
        "bank_analyst",
        email="outside-release-branch@example.com",
    )
    login(outside, DIRECT_ORIGIN, own, email=scoped_email)
    original, import_id = _staged_original(admin, headers, own)
    application_csv = b"application_key\nA-001\n"
    application = upload_source(admin, headers, own, kind="applications", payload=application_csv)
    app_source = {"dataset_version_id": application["dataset_version_id"], "delimiter": "comma"}
    loan_source = _reference_file(
        admin, headers, own, "loans", b"loan_key,application_key\nL-001,A-001\n"
    )
    body = {
        "branch_id": str(own.branch),
        "coverage_start": "2026-10-01",
        "as_of": "2026-10-31",
        "disbursement_import_id": import_id,
        "applications": app_source,
        "loans": loan_source,
    }
    path = "/api/v1/data-releases"
    edge = edge_client()
    assert_error(
        edge.post(path, json=body, headers={"Origin": origin, "Idempotency-Key": str(uuid4())}),
        401,
        "UNAUTHENTICATED",
    )
    assert_error(
        admin.post(path, json=body, headers={"Idempotency-Key": str(uuid4())}), 403, "FORBIDDEN"
    )
    assert_error(admin.post(path, json=body, headers=headers), 422, "VALIDATION_ERROR")
    assert_error(
        analyst.post(
            path,
            json=body | {"branch_id": str(alternate)},
            headers=analyst_headers | {"Idempotency-Key": str(uuid4())},
        ),
        404,
        "NOT_FOUND",
    )

    def create(payload, key=None):
        return admin.post(
            path, headers=headers | {"Idempotency-Key": key or str(uuid4())}, json=payload
        )

    for invalid in (body | {"as_of": 0}, body | {"as_of": "2026-09-30"}):
        assert_error(create(invalid), 422, "VALIDATION_ERROR")
    assert_error(create(body | {"disbursement_import_id": str(uuid4())}), 404, "NOT_FOUND")
    assert_error(create(body | {"loans": app_source}), 422, "RELEASE_INPUT_SCHEMA_MISMATCH")
    foreign_source = _reference_file(other, other_headers, foreign, "applications", application_csv)
    alternate_source = _reference_file(
        admin, headers, own, "applications", application_csv, branch=alternate
    )
    for inaccessible in (foreign_source, alternate_source):
        assert_error(create(body | {"applications": inaccessible}), 404, "NOT_FOUND")

    retry_key = str(uuid4())
    with audit_fault(owner, own, action="release.create"):
        assert_error(create(body, retry_key), 503, "RELEASE_UNAVAILABLE")
    barrier = Barrier(2)

    def simultaneous_create(_):
        barrier.wait(timeout=10)
        return create(body, retry_key)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(simultaneous_create, range(2))
    assert (first.status_code, second.status_code) == (201, 201)
    draft = first.json()
    assert second.json() == draft
    branch_receipt = path + "/" + draft["release_id"]
    assert first.headers["cache-control"] == second.headers["cache-control"] == "no-store"
    assert first.headers["location"] == second.headers["location"] == branch_receipt
    assert draft == {
        "release_id": str(UUID(draft["release_id"])),
        "state": "draft",
        "branch_id": body["branch_id"],
        "coverage_start": body["coverage_start"],
        "as_of": body["as_of"],
        "disbursements": {
            "import_id": import_id,
            "dataset_version_id": original["dataset_version_id"],
            "mapping_version": 1,
        },
        "applications": app_source,
        "loans": loan_source,
        "created_by": str(UUID(draft["created_by"])),
        "created_at": draft["created_at"],
    }
    (event,) = audit_for_requests(
        owner, own, tuple(UUID(r.headers["x-request-id"]) for r in (first, second))
    )
    assert event["action"] == "release.create"
    assert event["actor_id"] == UUID(draft["created_by"])
    assert event["resource_id"] == UUID(draft["release_id"])
    assert event["metadata"] == {"changed_fields": []}
    assert_error(create(body | {"as_of": "2026-11-01"}, retry_key), 409, "IDEMPOTENCY_CONFLICT")

    updated_csv = b"application_key\nA-002\n"
    latest = successful_upload(
        upload(
            admin,
            headers,
            branch=own.branch,
            key=str(uuid4()),
            payload=updated_csv,
            kind="applications",
            dataset_id=application["dataset_id"],
        ),
        updated_csv,
        2,
    )
    assert latest["dataset_version_id"] != app_source["dataset_version_id"]
    assert analyst.get(branch_receipt).json() == draft
    assert create(body, retry_key).json() == draft
    for secret in (retry_key, PRIVATE_VALUE, "A-001", "L-001"):
        assert secret not in first.text
    assert_error(other.get(branch_receipt), 404, "NOT_FOUND")
    assert_error(outside.get(branch_receipt), 404, "NOT_FOUND")
    assert_error(viewer.get(branch_receipt), 403, "FORBIDDEN")
    assert_error(edge.get(branch_receipt), 401, "UNAUTHENTICATED")
    assert edge.post(branch_receipt).status_code == 404
    assert edge.get(path).status_code == 404

    engine = admin.app.state.auth_resources.engine
    statement = text("SELECT id FROM app.data_releases WHERE id=:id")
    params = {"id": UUID(draft["release_id"])}
    with engine.connect() as connection:
        assert connection.scalar(statement, params) is None
    with tenant_transaction(engine, foreign.id) as connection:
        assert connection.scalar(statement, params) is None
    with tenant_transaction(engine, own.id) as connection:
        assert connection.scalar(statement, params) == params["id"]
        assert connection.scalar(text("SELECT count(*) FROM app.data_releases")) == 1

    foreign_key_check = text("""
        INSERT INTO app.data_releases (
            organization_id, branch_id, created_by, disbursement_import_id,
            applications_version_id, applications_delimiter, loans_version_id, loans_delimiter,
            coverage_start, as_of, idempotency_key_hash, request_hash
        )
        SELECT organization_id, branch_id, created_by, disbursement_import_id,
               :application, applications_delimiter, loans_version_id, loans_delimiter,
               coverage_start, as_of, repeat('a', 64), request_hash
        FROM app.data_releases WHERE id=:id
    """)
    with tenant_transaction(engine, own.id) as connection:
        with pytest.raises(DBAPIError) as error, connection.begin_nested():
            connection.execute(
                foreign_key_check,
                params | {"application": UUID(alternate_source["dataset_version_id"])},
            )
        assert error.value.orig.sqlstate == "23503"
