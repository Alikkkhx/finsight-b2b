"""Internal trusted subject and private results, never raw client role claims."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy.engine import Connection

from app.modules.auth.access.policy import EffectiveAccess


class SessionSubject(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        strict=True,
        extra="forbid",
        hide_input_in_errors=True,
        revalidate_instances="always",
    )
    organization_id: UUID
    user_id: UUID
    expected_authorization_version: int = Field(ge=1, le=2**63 - 1)
    request_id: UUID


@dataclass(frozen=True)
class SessionTokens:
    organization_id: UUID
    user_id: UUID
    session_id: UUID
    access_token: SecretStr = field(repr=False)
    refresh_token: SecretStr = field(repr=False)
    expires_at: datetime


@dataclass(frozen=True)
class AuthenticatedContext:
    connection: Connection = field(repr=False)
    access: EffectiveAccess
    session_id: UUID


@dataclass(frozen=True)
class SessionBinding:
    organization_id: UUID
    session_id: UUID
    expires_at: datetime
