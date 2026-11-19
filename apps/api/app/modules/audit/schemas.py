"""Frozen, allowlisted audit payloads. No free-text messages or arbitrary metadata."""

from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

_SCOPED_RESOURCES = {
    "dataset.upload": "dataset_version",
    "dataset.preview": "dataset_version",
    "dataset.map": "dataset_mapping",
    "dataset.validate": "quality_report",
    "dataset.import": "import_run",
    "release.create": "data_release",
    "release.publish": "data_release",
    "release.validate": "release_check",
    "release.control": "coverage_control",
    "job.queue": "job",
}


class AuditPayload(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        hide_input_in_errors=True,
        revalidate_instances="always",
    )


class AuditMetadata(AuditPayload):
    changed_fields: tuple[
        Literal["status", "normalized_email", "password", "roles", "branch_grants", "permissions"],
        ...,
    ] = Field(default=(), max_length=6)
    reason_code: (
        Literal["NOT_AUTHORIZED", "NOT_AUTHENTICATED", "INVALID_STATE", "VALIDATION_FAILED"] | None
    ) = None

    @model_validator(mode="after")
    def unique_fields(self) -> Self:
        if len(set(self.changed_fields)) != len(self.changed_fields):
            raise ValueError("Audit field names must be unique")
        return self


class AuditEvent(AuditPayload):
    organization_id: UUID
    actor_kind: Literal["user", "system", "anonymous"]
    actor_id: UUID | None = None
    branch_id: UUID | None = None
    action: Literal[
        "user.create",
        "user.update",
        "access.check",
        "session.create",
        "session.refresh",
        "session.revoke",
        "session.reuse",
        "dataset.upload",
        "dataset.preview",
        "dataset.map",
        "dataset.validate",
        "dataset.import",
        "release.create",
        "release.publish",
        "release.validate",
        "release.control",
        "job.queue",
    ]
    resource_type: Literal[
        "user",
        "organization",
        "branch",
        "session",
        "dataset_version",
        "dataset_mapping",
        "job",
        "quality_report",
        "import_run",
        "data_release",
        "release_check",
        "coverage_control",
    ]
    resource_id: UUID
    outcome: Literal["succeeded", "denied"]
    request_id: UUID
    metadata: AuditMetadata = Field(default_factory=AuditMetadata)

    @model_validator(mode="after")
    def consistent_event(self) -> Self:
        if (self.actor_kind == "user") != (self.actor_id is not None):
            raise ValueError("Audit actor reference is inconsistent")
        if self.action == "access.check":
            if self.outcome != "denied" or self.metadata.reason_code is None:
                raise ValueError("Access denial requires a reason code")
        elif self.action.startswith("session."):
            if (
                self.outcome != "succeeded"
                or self.resource_type != "session"
                or self.actor_kind == "anonymous"
                or self.branch_id is not None
                or self.metadata != AuditMetadata()
            ):
                raise ValueError("Session event is inconsistent")
        elif self.action in _SCOPED_RESOURCES:
            if (
                self.outcome != "succeeded"
                or self.resource_type != _SCOPED_RESOURCES[self.action]
                or self.actor_kind != ("system" if self.action == "release.control" else "user")
                or self.branch_id is None
                or self.metadata != AuditMetadata()
            ):
                raise ValueError("Scoped event is inconsistent")
        elif (
            self.outcome != "succeeded"
            or self.resource_type != "user"
            or self.actor_kind == "anonymous"
            or self.metadata.reason_code is not None
        ):
            raise ValueError("Account event is inconsistent")
        return self
