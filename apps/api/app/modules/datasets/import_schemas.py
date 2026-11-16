"""Public receipt of a completed staging import."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.datasets.csv_preview import MAX_ROWS
from app.modules.datasets.mapping_schemas import MappingVersion


class ImportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)

    import_id: UUID
    dataset_id: UUID
    dataset_version_id: UUID
    mapping_id: UUID
    mapping_version: MappingVersion
    report_id: UUID
    row_count: int = Field(ge=0, le=MAX_ROWS)
    state: Literal["staged"]
    created_at: datetime
