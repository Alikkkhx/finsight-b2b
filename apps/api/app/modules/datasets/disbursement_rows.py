"""Deterministic row conversions for schema 1 of disbursements."""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import BinaryIO, Literal, cast
from zoneinfo import ZoneInfo

from app.modules.datasets.csv_preview import CSV_DELIMITER_CHARS, csv_records
from app.modules.datasets.dataset_source import DatasetSourceError
from app.modules.datasets.mapping_schemas import DisbursementField, MappingColumn, MappingRequest

_ISO_CLOCK = r"[0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]{1,6})?)?"
_ISO_LOCAL = rf"[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}T{_ISO_CLOCK}"
_ISO_OFFSET = rf"{_ISO_LOCAL}(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
_RU_LOCAL = r"[0-9]{2}\.[0-9]{2}\.[0-9]{4} [0-9]{2}:[0-9]{2}(?::[0-9]{2})?"
_KEY_BREAKS = re.compile(r"[\t\r\n\u2028\u2029]")


@dataclass(frozen=True, slots=True)
class Disbursement:
    event_key: str = field(repr=False)
    loan_key: str = field(repr=False)
    application_key: str = field(repr=False)
    disbursement_at: datetime = field(repr=False)
    amount: Decimal = field(repr=False)
    currency: Literal["KZT"] = field(repr=False)
    status: Literal["posted"] = field(repr=False)


class DisbursementValueError(DatasetSourceError):
    def __init__(self, code: str, row: int, field_name: DisbursementField):
        super().__init__(422, code, "A mapped field is invalid.", row=row)
        self.field_name = field_name


def valid_disbursement_key(value: str) -> bool:
    return bool(value.strip()) and not _KEY_BREAKS.search(value)


def _amount(value: str, separator: str) -> Decimal:
    parts = value.split(separator, maxsplit=1)
    whole = parts[0].lstrip("0") or "0"
    if not re.fullmatch(r"[0-9]+", parts[0]) or len(whole) > 18:
        raise ValueError
    if len(parts) == 1:
        return Decimal(whole)
    if not re.fullmatch(r"[0-9]{1,2}", parts[1]):
        raise ValueError
    return Decimal(f"{whole}.{parts[1]}")


def _timestamp(value: str, rule: MappingColumn) -> datetime:
    if rule.datetime_format == "iso8601_offset":
        if not re.fullmatch(_ISO_OFFSET, value):
            raise ValueError
        return datetime.fromisoformat(value).astimezone(UTC)

    if rule.datetime_format == "iso_local" and re.fullmatch(_ISO_LOCAL, value):
        local = datetime.fromisoformat(value)
    elif rule.datetime_format == "ru_local" and re.fullmatch(_RU_LOCAL, value):
        template = "%d.%m.%Y %H:%M" if len(value) == 16 else "%d.%m.%Y %H:%M:%S"
        local = datetime.strptime(value, template)
    else:
        raise ValueError
    if rule.source_timezone is None:
        raise ValueError
    zone = ZoneInfo(rule.source_timezone)
    earlier = local.replace(tzinfo=zone, fold=0)
    later = local.replace(tzinfo=zone, fold=1)
    # Different folds represent an overlap or a gap. Both require an explicit offset.
    if earlier.utcoffset() != later.utcoffset():
        raise ValueError
    return earlier.astimezone(UTC)


def convert_disbursement_cell(
    value: str, rule: MappingColumn, row: int
) -> str | Decimal | datetime:
    value = value.strip() if rule.trim else value
    name = rule.target_field
    if not value.strip():
        raise DisbursementValueError("REQUIRED_VALUE", row, name)
    try:
        if name == "amount":
            return _amount(value, rule.decimal_separator or ".")
        if name == "disbursement_at":
            return _timestamp(value, rule)
        if name == "currency":
            if value == "KZT":
                return value
        elif name == "status":
            if value == "posted":
                return value
        elif valid_disbursement_key(value):
            return value
    except ValueError, OverflowError:
        pass
    raise DisbursementValueError("INVALID_VALUE", row, name) from None


@contextmanager
def mapped_csv_records(
    original: BinaryIO,
    rules: MappingRequest,
    *,
    max_rows: int,
    max_columns: int,
    deadline: float,
) -> Iterator[tuple[list[tuple[int, MappingColumn]], Iterator[list[str]]]]:
    with csv_records(
        original,
        CSV_DELIMITER_CHARS[rules.delimiter],
        max_rows=max_rows,
        max_columns=max_columns,
        deadline=deadline,
    ) as (columns, records):
        indices = {column: index for index, column in enumerate(columns)}
        ordered = sorted(rules.columns, key=lambda rule: rule.target_field)
        selected = []
        for rule in ordered:
            if rule.source_column not in indices:
                raise DisbursementValueError("MAPPING_SOURCE_COLUMN_MISSING", 1, rule.target_field)
            selected.append((indices[rule.source_column], rule))
        yield selected, records


def map_disbursements(
    original: BinaryIO,
    rules: MappingRequest,
    *,
    max_rows: int,
    max_columns: int,
    deadline: float,
) -> tuple[Disbursement, ...]:
    with mapped_csv_records(
        original, rules, max_rows=max_rows, max_columns=max_columns, deadline=deadline
    ) as (selected, records):
        result = []
        for row, values in enumerate(records, 2):
            mapped = {
                rule.target_field: convert_disbursement_cell(values[index], rule, row)
                for index, rule in selected
            }
            result.append(
                Disbursement(
                    event_key=cast(str, mapped["event_key"]),
                    loan_key=cast(str, mapped["loan_key"]),
                    application_key=cast(str, mapped["application_key"]),
                    disbursement_at=cast(datetime, mapped["disbursement_at"]),
                    amount=cast(Decimal, mapped["amount"]),
                    currency=cast(Literal["KZT"], mapped["currency"]),
                    status=cast(Literal["posted"], mapped["status"]),
                )
            )
        return tuple(result)
