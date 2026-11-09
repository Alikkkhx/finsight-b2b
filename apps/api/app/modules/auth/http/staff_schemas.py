"""Staff wire schemas with complete access assignments and safe projections."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_serializer, field_validator

from app.modules.auth.access.schemas import AccessAssignment, ExtraPermission, RoleCode, ScopeMode
from app.modules.auth.passwords import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH


class StaffAssignment(AccessAssignment):
    # JSON arrays and UUID strings are converted into the existing strict domain command.
    model_config = ConfigDict(from_attributes=True)
    roles: tuple[RoleCode, ...] = Field(strict=False, max_length=4)
    scope_mode: ScopeMode = Field()
    branch_ids: tuple[Annotated[UUID, Field(strict=False)], ...] = Field(
        strict=False, max_length=1000
    )
    permissions: tuple[ExtraPermission, ...] = Field(strict=False, max_length=1)


class StaffCommand(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class CreateStaffRequest(StaffCommand):
    email: str = Field(min_length=3, max_length=320, repr=False)
    password: SecretStr = Field(
        min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH, repr=False
    )
    assignment: StaffAssignment


class StaffVersionRequest(StaffCommand):
    expected_authorization_version: str = Field(pattern=r"^[1-9][0-9]{0,18}$")

    @field_validator("expected_authorization_version")
    @classmethod
    def bounded_version(cls, value: str) -> str:
        if int(value) > 2**63 - 1:
            raise ValueError("Authorization version is out of range")
        return value


class ReplaceStaffAccessRequest(StaffVersionRequest):
    assignment: StaffAssignment


class StaffMemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid", hide_input_in_errors=True)

    id: UUID
    email: str = Field(repr=False)
    status: Literal["active", "inactive"]
    authorization_version: int
    assignment: StaffAssignment

    @field_serializer("authorization_version")
    def serialize_version(self, value: int) -> str:
        return str(value)


class StaffListResponse(BaseModel):
    items: list[StaffMemberResponse]
    next_cursor: UUID | None
