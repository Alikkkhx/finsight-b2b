"""Explicit expected parent and an immutable, version-bound publication receipt."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.modules.datasets.release_schemas import PublishedReleaseResponse


class PublishReleaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    parent_release_id: UUID | None


class PublicationResponse(BaseModel):
    release: PublishedReleaseResponse
    parent_release_id: UUID | None
    validation_id: UUID
    manifest_hash: str
    state: Literal["published"] = "published"
    published_by: UUID
    published_at: datetime
