"""Explicit safe account projection; not an authentication response or credential DTO."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True, hide_input_in_errors=True)

    id: UUID
    organization_id: UUID
    normalized_email: str = Field(repr=False)
    status: Literal["active", "inactive"]
    created_at: datetime
