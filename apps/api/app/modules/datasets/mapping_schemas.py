"""Typed mapping rules for the first canonical disbursement schema."""

import hashlib
import json
import re
from typing import Annotated, Literal, Self, get_args
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictBool, model_validator

from app.modules.datasets.csv_preview import MAX_COLUMNS, MAX_PREVIEW_CELL_CHARS, CsvDelimiter

MAPPING_KIND = "disbursements"
MAPPING_SCHEMA_VERSION = 1
DisbursementField = Literal[
    "event_key", "loan_key", "application_key", "disbursement_at", "amount", "currency", "status"
]
DecimalSeparator = Literal[".", ","]
DateTimeFormat = Literal["iso8601_offset", "iso_local", "ru_local"]
SourceTimezone = Literal["Asia/Almaty", "UTC"]
MappingVersion = Annotated[int, Field(strict=True, ge=1, le=2_147_483_647)]
ExpectedMappingVersion = Annotated[int, Field(strict=True, ge=1, le=2_147_483_646)]
_REQUIRED_FIELDS = frozenset(get_args(DisbursementField))
_UNSAFE_COLUMN_TEXT = re.compile(r"[\x00-\x08\x0a-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]")


def _source_column(value: str) -> str:
    if not value.strip() or _UNSAFE_COLUMN_TEXT.search(value):
        raise ValueError("Invalid source column name")
    return value


SourceColumn = Annotated[
    str,
    Field(strict=True, min_length=1, max_length=MAX_PREVIEW_CELL_CHARS),
    AfterValidator(_source_column),
]


class MappingColumn(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    source_column: SourceColumn = Field(repr=False)
    target_field: DisbursementField
    trim: StrictBool = False
    decimal_separator: DecimalSeparator | None = None
    datetime_format: DateTimeFormat | None = None
    source_timezone: SourceTimezone | None = None

    @model_validator(mode="after")
    def _validate_rules(self) -> Self:
        if (self.target_field == "amount") != (self.decimal_separator is not None):
            raise ValueError("A decimal separator is required exclusively for amount")
        if (self.target_field == "disbursement_at") != (self.datetime_format is not None):
            raise ValueError("A date-time format is required exclusively for disbursement_at")
        if (self.datetime_format in ("iso_local", "ru_local")) != (
            self.source_timezone is not None
        ):
            raise ValueError(
                "A source timezone is required exclusively for local date-time formats"
            )
        return self


class MappingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    dataset_version_id: UUID
    expected_mapping_version: ExpectedMappingVersion | None
    delimiter: CsvDelimiter
    columns: list[MappingColumn] = Field(min_length=1, max_length=MAX_COLUMNS, repr=False)

    @model_validator(mode="after")
    def _validate_columns(self) -> Self:
        sources = {column.source_column for column in self.columns}
        targets = {column.target_field for column in self.columns}
        if len(sources) != len(self.columns):
            raise ValueError("Source columns must be unique")
        if len(targets) != len(self.columns):
            raise ValueError("Target fields must be unique")
        if targets != _REQUIRED_FIELDS:
            raise ValueError("Every required disbursement field must be mapped")
        return self


class MappingResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    dataset_id: UUID
    dataset_version_id: UUID
    mapping_id: UUID
    mapping_version: MappingVersion
    schema_version: MappingVersion
    checksum: str = Field(pattern=r"^[0-9a-f]{64}$")
    delimiter: CsvDelimiter
    columns: list[MappingColumn] = Field(min_length=1, max_length=MAX_COLUMNS, repr=False)


def canonical_mapping(command: MappingRequest) -> list[dict[str, str | bool | None]]:
    """Serialize the rules with stable field order and explicit defaults."""
    return [
        column.model_dump(mode="json")
        for column in sorted(command.columns, key=lambda column: column.target_field)
    ]


def mapping_checksum(command: MappingRequest, schema_version: int = MAPPING_SCHEMA_VERSION) -> str:
    """Identify mapping semantics independently of request IDs or an optimistic lock."""
    payload = {
        "kind": MAPPING_KIND,
        "schema_version": schema_version,
        "delimiter": command.delimiter,
        "columns": canonical_mapping(command),
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
