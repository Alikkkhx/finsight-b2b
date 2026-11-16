"""Cell conversion edge cases for the canonical disbursement mapping."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from app.modules.datasets.disbursement_rows import DisbursementValueError, convert_disbursement_cell
from app.modules.datasets.mapping_schemas import MappingColumn


@pytest.mark.parametrize("raw", ["-1", "1e3", "NaN", "1,000", "1000000000000000000", "1.5", " 2"])
def test_invalid_amounts_do_not_leak_cells(raw):
    rule = MappingColumn(source_column="amount", target_field="amount", decimal_separator=",")
    with pytest.raises(DisbursementValueError) as failure:
        convert_disbursement_cell(raw, rule, 9)
    assert (failure.value.code, failure.value.row, failure.value.field_name) == (
        "INVALID_VALUE",
        9,
        "amount",
    )


def test_full_precision_amount_and_configured_trim():
    rule = MappingColumn(
        source_column="amount", target_field="amount", decimal_separator=",", trim=True
    )
    assert convert_disbursement_cell(" 999999999999999999,99 ", rule, 2) == Decimal(
        "999999999999999999.99"
    )


@pytest.mark.parametrize(
    ("raw", "format_name", "zone", "expected"),
    [
        (
            "2026-10-01T09:15:03.123456+05:00",
            "iso8601_offset",
            None,
            datetime(2026, 10, 1, 4, 15, 3, 123456, tzinfo=UTC),
        ),
        ("01.10.2026 09:15", "ru_local", "Asia/Almaty", datetime(2026, 10, 1, 4, 15, tzinfo=UTC)),
        ("2026-10-01T09:15Z", "iso8601_offset", None, datetime(2026, 10, 1, 9, 15, tzinfo=UTC)),
    ],
)
def test_explicit_date_formats_and_exact_utc(raw, format_name, zone, expected):
    rule = MappingColumn(
        source_column="timestamp",
        target_field="disbursement_at",
        datetime_format=format_name,
        source_timezone=zone,
    )
    assert convert_disbursement_cell(raw, rule, 2) == expected


@pytest.mark.parametrize("raw", ["2024-02-29T23:30:00", "2026-02-30T09:15", "2026-10-01T09:15Z"])
def test_invalid_or_ambiguous_local_time(raw):
    rule = MappingColumn(
        source_column="timestamp",
        target_field="disbursement_at",
        datetime_format="iso_local",
        source_timezone="Asia/Almaty",
    )
    with pytest.raises(DisbursementValueError) as failure:
        convert_disbursement_cell(raw, rule, 2)
    assert failure.value.code == "INVALID_VALUE"
