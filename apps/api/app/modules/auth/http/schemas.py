"""Public authentication DTOs exclude bearer credentials and arbitrary role claims."""

import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from app.modules.auth.emails import normalize_email


class LoginRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    organization_slug: str = Field(min_length=1, max_length=63, repr=False)
    email: str = Field(min_length=3, max_length=320, repr=False)
    password: SecretStr = Field(min_length=15, max_length=128, repr=False)

    @field_validator("organization_slug")
    @classmethod
    def valid_slug(cls, value):
        if re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value) is None:
            raise ValueError("Invalid organization slug")
        return value

    @field_validator("email")
    @classmethod
    def valid_email(cls, value):
        return normalize_email(value)


class AuthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)
    status: Literal["authenticated", "logged_out"]


class CsrfResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)
    csrf_token: str


class IdentityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)
    organization_id: UUID
    user_id: UUID
    roles: list[Literal["organization_admin", "bank_analyst", "branch_manager", "viewer"]]
    branch_ids: list[UUID]
    permissions: list[str]
    authorization_version: int
