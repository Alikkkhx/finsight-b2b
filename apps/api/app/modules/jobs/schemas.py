"""Trusted parse-job input and the restricted public status projection."""

from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.modules.datasets.csv_preview import CsvDelimiter
from app.modules.jobs.models import AttemptState, JobErrorCode, JobState


class ParseJobRequest(BaseModel):
    """Only a trusted caller supplies IDs for the internal enqueue operation."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        frozen=True,
        hide_input_in_errors=True,
        revalidate_instances="always",
    )

    job_id: UUID
    dataset_version_id: UUID
    delimiter: CsvDelimiter
    request_id: UUID


class JobAttemptStatus(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)

    ordinal: int = Field(ge=1, le=3)
    state: AttemptState
    started_at: AwareDatetime
    finished_at: AwareDatetime | None
    error_code: JobErrorCode | None


class JobStatus(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)

    job_id: UUID
    kind: Literal["parse_file"]
    state: JobState
    dataset_version_id: UUID
    created_at: AwareDatetime
    started_at: AwareDatetime | None
    finished_at: AwareDatetime | None
    error_code: JobErrorCode | None
    attempts: list[JobAttemptStatus] = Field(max_length=3)
