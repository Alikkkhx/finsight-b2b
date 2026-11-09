"""Disbursement mapping rules and deterministic identity."""

import json
from uuid import UUID

import pytest
from app.modules.datasets.mapping_schemas import (
    MappingColumn,
    MappingRequest,
    MappingResponse,
    canonical_mapping,
    mapping_checksum,
)
from pydantic import ValidationError

VERSION_ID = "71832224-26b2-4734-870e-0b3d005997d8"
MAPPING_ID = "a95832e4-ab24-4f20-b5c1-3ae629af5965"
DATASET_ID = "0b3d9f2b-c039-41fd-ae97-c968672bbbd3"
CHECKSUM = "53e5292f8387dba31e259b49bf85e6fc04e8af947baf0f415bb548d552bf605b"


@pytest.fixture
def payload():
    return {
        "dataset_version_id": VERSION_ID,
        "expected_mapping_version": None,
        "delimiter": "semicolon",
        "columns": [
            {"source_column": "Event", "target_field": "event_key"},
            {"source_column": "Loan", "target_field": "loan_key"},
            {"source_column": "App", "target_field": "application_key"},
            {
                "source_column": "Time\tlocal",
                "target_field": "disbursement_at",
                "datetime_format": "ru_local",
                "source_timezone": "Asia/Almaty",
            },
            {
                "source_column": " Сумма ",
                "target_field": "amount",
                "decimal_separator": ",",
                "trim": True,
            },
            {"source_column": "Currency", "target_field": "currency"},
            {"source_column": "State", "target_field": "status"},
        ],
    }


def test_canonical_rules_preserve_source_names_and_use_a_stable_checksum(payload):
    command = MappingRequest.model_validate_json(json.dumps(payload))
    assert command.dataset_version_id == UUID(VERSION_ID)
    ordered = canonical_mapping(command)
    assert [column["target_field"] for column in ordered] == [
        "amount",
        "application_key",
        "currency",
        "disbursement_at",
        "event_key",
        "loan_key",
        "status",
    ]
    assert ordered[0] == {
        "source_column": " Сумма ",
        "target_field": "amount",
        "trim": True,
        "decimal_separator": ",",
        "datetime_format": None,
        "source_timezone": None,
    }
    assert ordered[3]["source_column"] == "Time\tlocal"
    assert ordered[3]["trim"] is False
    assert mapping_checksum(command) == CHECKSUM
    assert " Сумма " not in repr(command)
    assert " Сумма " not in repr(command.columns[4])

    reordered = MappingRequest.model_validate(
        {
            **payload,
            "dataset_version_id": DATASET_ID,
            "expected_mapping_version": 2,
            "columns": list(reversed(ordered)),
        }
    )
    assert canonical_mapping(reordered) == ordered
    assert mapping_checksum(reordered) == CHECKSUM

    response = MappingResponse(
        dataset_id=UUID(DATASET_ID),
        dataset_version_id=UUID(VERSION_ID),
        mapping_id=UUID(MAPPING_ID),
        mapping_version=2_147_483_647,
        schema_version=1,
        checksum=CHECKSUM,
        delimiter="semicolon",
        columns=[MappingColumn.model_validate(column) for column in ordered],
    )
    assert response.model_dump(mode="json")["columns"] == ordered


@pytest.mark.parametrize(
    "index,updates",
    [
        (0, {"source_column": "new event column"}),
        (1, {"trim": True}),
        (3, {"source_timezone": "UTC"}),
        (3, {"datetime_format": "iso_local"}),
        (4, {"decimal_separator": "."}),
    ],
)
def test_semantic_rule_changes_change_the_checksum(payload, index, updates):
    payload["columns"][index].update(updates)
    assert mapping_checksum(MappingRequest.model_validate(payload)) != CHECKSUM


def test_schema_version_and_delimiter_change_the_checksum(payload):
    command = MappingRequest.model_validate(payload)
    assert mapping_checksum(command, schema_version=2) != CHECKSUM
    assert (
        mapping_checksum(MappingRequest.model_validate({**payload, "delimiter": "tab"})) != CHECKSUM
    )


@pytest.mark.parametrize("bad_version", [True, 0, -1, "1", 1.5, 2_147_483_647])
def test_optimistic_version_is_an_integer_in_range(payload, bad_version):
    with pytest.raises(ValidationError):
        MappingRequest.model_validate({**payload, "expected_mapping_version": bad_version})


def test_nullable_optimistic_version_field_is_required(payload):
    del payload["expected_mapping_version"]
    with pytest.raises(ValidationError):
        MappingRequest.model_validate(payload)


def test_all_required_targets_must_be_mapped_once(payload):
    columns = payload["columns"]
    for invalid in (columns[:-1], [*columns, {**columns[0], "source_column": "Another Event"}]):
        with pytest.raises(ValidationError):
            MappingRequest.model_validate({**payload, "columns": invalid})


def test_same_source_column_cannot_be_mapped_twice(payload):
    payload["columns"][1]["source_column"] = payload["columns"][0]["source_column"]
    with pytest.raises(ValidationError):
        MappingRequest.model_validate(payload)


@pytest.mark.parametrize(
    "updates",
    [
        {"target_field": "portfolio_name"},
        {"trim": 1},
        {"trim": "true"},
        {"expression": "unregistered transformation"},
        {"decimal_separator": "."},
        {"datetime_format": "iso_local"},
        {"source_timezone": "UTC"},
        {"source_column": ""},
        {"source_column": " \t "},
        {"source_column": "x" * 129},
        {"source_column": "unsafe\x00text"},
        {"source_column": "unsafe\ntext"},
        {"source_column": "unsafe\rtext"},
        {"source_column": "unsafe\u2028text"},
        {"source_column": "unsafe\ud800text"},
        {"source_column": 17},
    ],
)
def test_disallowed_headers_targets_and_rules_fail_validation(updates):
    with pytest.raises(ValidationError):
        MappingColumn.model_validate(
            {"source_column": "Event", "target_field": "event_key"} | updates
        )


@pytest.mark.parametrize("separator", [None, "", "thousands"])
def test_amount_requires_an_explicit_supported_decimal_separator(separator):
    with pytest.raises(ValidationError):
        MappingColumn.model_validate(
            {
                "source_column": "Amount",
                "target_field": "amount",
                "decimal_separator": separator,
            }
        )


@pytest.mark.parametrize(
    "date_format,timezone",
    [
        (None, None),
        ("ru_local", None),
        ("iso_local", None),
        ("iso_local", "Europe/London"),
        ("iso8601_offset", "UTC"),
        ("MM/DD/YYYY", "UTC"),
    ],
)
def test_datetime_requires_a_supported_format_and_matching_timezone(date_format, timezone):
    with pytest.raises(ValidationError):
        MappingColumn.model_validate(
            {
                "source_column": "Time",
                "target_field": "disbursement_at",
                "datetime_format": date_format,
                "source_timezone": timezone,
            }
        )


@pytest.mark.parametrize(
    "date_format,timezone",
    [("iso8601_offset", None), ("ru_local", "Asia/Almaty"), ("iso_local", "UTC")],
)
def test_supported_date_formats_allow_exact_128_character_source_names(date_format, timezone):
    assert (
        MappingColumn(
            source_column="x" * 128,
            target_field="disbursement_at",
            datetime_format=date_format,
            source_timezone=timezone,
        ).datetime_format
        == date_format
    )
