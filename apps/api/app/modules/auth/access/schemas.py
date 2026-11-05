"""Strict commands for trusted control-plane callers, never client role claims."""

from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

RoleCode = Literal["organization_admin", "bank_analyst", "branch_manager", "viewer"]
ExtraPermission = Literal["customer_evidence:read"]
ScopeMode = Literal["assigned", "all"]


class AccessPayload(BaseModel):
    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        hide_input_in_errors=True,
        revalidate_instances="always",
    )


class AccessAssignment(AccessPayload):
    roles: tuple[RoleCode, ...] = Field(default=(), max_length=4)
    scope_mode: ScopeMode = "assigned"
    branch_ids: tuple[UUID, ...] = Field(default=(), max_length=1000)
    permissions: tuple[ExtraPermission, ...] = Field(default=(), max_length=1)

    @model_validator(mode="after")
    def valid_assignment(self) -> Self:
        for values in (self.roles, self.branch_ids, self.permissions):
            if len(set(values)) != len(values):
                raise ValueError("Access assignment contains duplicates")
        roles = set(self.roles)
        if not roles and (self.branch_ids or self.permissions or self.scope_mode != "assigned"):
            raise ValueError("An empty role set cannot retain grants")
        if "organization_admin" in roles:
            if self.scope_mode != "assigned" or self.branch_ids:
                raise ValueError("Administrator scope is determined by its role")
        if self.scope_mode == "all" and ("branch_manager" in roles or self.branch_ids):
            raise ValueError("All scope is incompatible with this assignment")
        if self.permissions and not roles.intersection(
            {"organization_admin", "bank_analyst", "branch_manager"}
        ):
            raise ValueError("Customer permission requires an eligible role")
        return self


class AccessSubject(AccessPayload):
    organization_id: UUID
    actor_id: UUID
    target_user_id: UUID
    request_id: UUID
    expected_authorization_version: int = Field(ge=1, le=9223372036854775807)


class AccessChange(AccessSubject):
    assignment: AccessAssignment
