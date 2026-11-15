"""CSV upload metadata and its public result."""

import re
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.modules.datasets.csv_preview import CsvDelimiter

DatasetKind = Literal[
    "applications",
    "decisions",
    "loans",
    "disbursements",
    "loan_snapshots",
    "customer_loan_links",
    "customer_segments",
    "payment_schedules",
    "payment_obligations",
    "payments",
    "payment_allocations",
    "kpi_targets",
]


def _safe_basename(value: str) -> str:
    if (
        not value.lower().endswith(".csv")
        or not value[:-4].strip()
        or "/" in value
        or "\\" in value
        or re.search(r"[\x00-\x1f\x7f-\x9f]", value) is not None
    ):
        raise ValueError("Invalid file name")
    return value


FileName = Annotated[
    str, StringConstraints(min_length=1, max_length=255), AfterValidator(_safe_basename)
]
IdempotencyKey = Annotated[
    str, StringConstraints(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._~-]+$")
]


class UploadCommand(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid", hide_input_in_errors=True)

    branch_id: UUID
    kind: DatasetKind
    file_name: FileName = Field(repr=False)
    dataset_id: UUID | None = None
    delimiter: CsvDelimiter = "comma"
    idempotency_key: IdempotencyKey = Field(repr=False)


class UploadResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        extra="forbid",
        hide_input_in_errors=True,
        json_schema_serialization_defaults_required=True,
    )

    dataset_id: UUID
    dataset_version_id: UUID
    ordinal: int = Field(gt=0)
    state: Literal["uploaded"] = "uploaded"
    checksum: str = Field(pattern=r"^[0-9a-f]{64}$")
    size: int = Field(gt=0, le=25 * 1024 * 1024)
    job_id: UUID | None
    status_url: str | None
