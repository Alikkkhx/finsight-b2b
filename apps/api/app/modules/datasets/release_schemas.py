"""Public release draft inputs and metadata receipts."""

import re
from datetime import date, datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, model_validator

from app.modules.datasets.mapping_schemas import MappingVersion
from app.modules.datasets.reconciliation_schemas import ReferenceFile


def _iso_date(value: object) -> object:
    if not isinstance(value, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
        raise ValueError("Expected an ISO calendar date")
    return value


IsoDate = Annotated[date, BeforeValidator(_iso_date)]


class DraftReleaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    branch_id: UUID
    coverage_start: IsoDate
    as_of: IsoDate
    disbursement_import_id: UUID
    applications: ReferenceFile
    loans: ReferenceFile

    @model_validator(mode="after")
    def ordered_coverage(self) -> Self:
        if self.coverage_start > self.as_of:
            raise ValueError("Coverage start must precede or equal the as_of date")
        return self


class DraftDisbursements(BaseModel):
    import_id: UUID
    dataset_version_id: UUID
    mapping_version: MappingVersion


class DataReleaseResponse(BaseModel):
    release_id: UUID
    branch_id: UUID
    coverage_start: date
    as_of: date
    disbursements: DraftDisbursements
    applications: ReferenceFile
    loans: ReferenceFile
    state: Literal["draft", "published"]
    created_by: UUID
    created_at: datetime


class DraftReleaseResponse(DataReleaseResponse):
    state: Literal["draft"]


class PublishedReleaseResponse(DataReleaseResponse):
    state: Literal["published"]
