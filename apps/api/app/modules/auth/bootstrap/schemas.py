"""Bootstrap input contains no caller-controlled identity, role or password fields."""

import re
import unicodedata
from dataclasses import dataclass
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.auth.emails import normalize_email


class BootstrapSpec(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        strict=True,
        extra="forbid",
        hide_input_in_errors=True,
        revalidate_instances="always",
    )
    organization_slug: str = Field(min_length=1, max_length=63, repr=False)
    organization_name: str = Field(min_length=1, max_length=255, repr=False)
    admin_email: str = Field(min_length=3, max_length=320, repr=False)

    @field_validator("organization_slug")
    @classmethod
    def canonical_slug(cls, value: str) -> str:
        if re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value) is None:
            raise ValueError("Invalid organization slug")
        return value

    @field_validator("organization_name")
    @classmethod
    def safe_name(cls, value: str) -> str:
        if any(unicodedata.category(character).startswith("C") for character in value):
            raise ValueError("Invalid organization name")
        value = value.strip()
        if not value:
            raise ValueError("Invalid organization name")
        return value

    @field_validator("admin_email")
    @classmethod
    def canonical_email(cls, value: str) -> str:
        return normalize_email(value)


@dataclass(frozen=True)
class BootstrapResult:
    organization_id: UUID
    admin_user_id: UUID
    request_id: UUID
    audit_id: UUID
