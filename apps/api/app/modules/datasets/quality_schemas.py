"""Bounded, safe diagnostics for one immutable CSV quality report."""

from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.datasets.csv_preview import MAX_ROWS
from app.modules.datasets.mapping_schemas import DisbursementField, MappingVersion

MAX_ISSUES = 1000
IssueCode = Literal["REQUIRED_VALUE", "INVALID_VALUE", "DUPLICATE_EVENT_KEY"]


class QualityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    dataset_version_id: UUID
    mapping_version: MappingVersion


class QualityIssue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)

    row: int = Field(ge=2, le=MAX_ROWS + 1)
    field: DisbursementField
    code: IssueCode

    @model_validator(mode="after")
    def valid_duplicate(self) -> Self:
        if self.code == "DUPLICATE_EVENT_KEY" and self.field != "event_key":
            raise ValueError("Duplicate code requires the event key field")
        return self


class QualityReportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)

    report_id: UUID
    dataset_id: UUID
    dataset_version_id: UUID
    mapping_id: UUID
    mapping_version: MappingVersion
    state: Literal["validated", "rejected"]
    row_count: int = Field(ge=0, le=MAX_ROWS)
    error_count: int = Field(ge=0, le=MAX_ROWS * 7)
    errors: list[QualityIssue] = Field(max_length=MAX_ISSUES)
    created_at: datetime

    @model_validator(mode="after")
    def coherent_counts(self) -> Self:
        if (
            (self.state == "validated") != (self.error_count == 0)
            or self.error_count > self.row_count * 7
            or len(self.errors) != min(self.error_count, MAX_ISSUES)
            or any(issue.row > self.row_count + 1 for issue in self.errors)
        ):
            raise ValueError("Quality report counts are inconsistent")
        return self
