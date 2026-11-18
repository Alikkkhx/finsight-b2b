"""Versioned release verdicts and operator-supplied coverage controls."""

from datetime import date, datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.datasets.release_schemas import DraftReleaseResponse

Hash = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class StrictPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class ExpectedPopulation(StrictPayload):
    row_count: int = Field(strict=True, ge=0, le=100_000)
    sha256: Hash


class CoverageControlInput(StrictPayload):
    control_id: UUID
    reference: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._~-]+$")
    coverage_start: date
    as_of: date
    profile: Literal["disbursement-release-v1"]
    disbursements: ExpectedPopulation
    applications: ExpectedPopulation
    loans: ExpectedPopulation

    @model_validator(mode="after")
    def ordered_period(self) -> Self:
        if self.coverage_start > self.as_of:
            raise ValueError("Invalid control period")
        return self


class ReleaseValidationRequest(StrictPayload):
    control_id: UUID | None = None


class ReleaseIssue(StrictPayload):
    source: Literal["release", "disbursements", "applications", "loans"]
    row: int | None = Field(default=None, ge=1, le=100_001)
    field: (
        Literal[
            "application_key",
            "loan_key",
            "event_key",
            "disbursement_at",
            "amount",
            "currency",
            "status",
        ]
        | None
    ) = None
    code: Literal[
        "APPLICATION_NOT_FOUND",
        "LOAN_NOT_FOUND",
        "LOAN_APPLICATION_MISMATCH",
        "REFERENCE_HEADER_MISSING",
        "INVALID_REFERENCE_KEY",
        "DUPLICATE_REFERENCE_KEY",
        "INVALID_CSV",
        "CSV_LIMIT_EXCEEDED",
        "SOURCE_INTEGRITY_MISMATCH",
        "MAPPING_SOURCE_COLUMN_MISSING",
        "REQUIRED_VALUE",
        "INVALID_VALUE",
        "DUPLICATE_EVENT_KEY",
        "COVERAGE_UNCONFIRMED",
        "COVERAGE_PERIOD_MISMATCH",
        "COVERAGE_POPULATION_MISMATCH",
        "OUTSIDE_COVERAGE",
    ]


class ReleaseValidationResponse(StrictPayload):
    validation_id: UUID
    release: DraftReleaseResponse
    control_id: UUID | None
    rules_version: Literal[1]
    input_checksum: Hash
    state: Literal["validated", "rejected"]
    error_count: int = Field(ge=0, le=1_000_000)
    errors: list[ReleaseIssue] = Field(max_length=1000)
    created_at: datetime

    @model_validator(mode="after")
    def consistent_result(self) -> Self:
        if (self.state == "validated") != (self.error_count == 0) or len(self.errors) != min(
            self.error_count, 1000
        ):
            raise ValueError("Inconsistent release verdict")
        return self
