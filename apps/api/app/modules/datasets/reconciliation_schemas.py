"""Exact reference-source selection and bounded relationship diagnostics."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.datasets.csv_preview import MAX_ROWS, CsvDelimiter
from app.modules.datasets.mapping_schemas import MappingVersion
from app.modules.datasets.quality_schemas import MAX_ISSUES


class _StrictPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class ReferenceFile(_StrictPayload):
    dataset_version_id: UUID
    delimiter: CsvDelimiter


class ReconcileRequest(_StrictPayload):
    dataset_version_id: UUID
    import_id: UUID
    applications: ReferenceFile
    loans: ReferenceFile


class ReconciliationIssue(_StrictPayload):
    source: Literal["loans", "disbursements"]
    row: int = Field(ge=2, le=MAX_ROWS + 1)
    field: Literal["application_key", "loan_key"]
    code: Literal["APPLICATION_NOT_FOUND", "LOAN_NOT_FOUND", "LOAN_APPLICATION_MISMATCH"]


class ReconcileResponse(_StrictPayload):
    dataset_id: UUID
    dataset_version_id: UUID
    import_id: UUID
    mapping_version: MappingVersion
    applications: ReferenceFile
    loans: ReferenceFile
    state: Literal["matched", "rejected"]
    disbursement_count: int = Field(ge=0, le=MAX_ROWS)
    error_count: int = Field(ge=0, le=MAX_ROWS * 4)
    errors: list[ReconciliationIssue] = Field(max_length=MAX_ISSUES)
