"""Authorization vocabulary, not registration of unimplemented business endpoints."""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from app.modules.auth.access.schemas import AccessAssignment

Capability = Literal[
    "users:manage",
    "settings:manage",
    "branches:manage",
    "data:import",
    "plans:prepare",
    "plans:approve",
    "analytics:read",
    "investigations:create",
    "reports:create",
    "reports:read",
    "audit:read_organization",
    "audit:read_own",
    "customer_evidence:read",
]

SCOPED = frozenset(
    {
        "data:import",
        "plans:prepare",
        "plans:approve",
        "analytics:read",
        "investigations:create",
        "reports:create",
        "reports:read",
        "customer_evidence:read",
    }
)
ROLE_PERMISSIONS = {
    "organization_admin": frozenset(
        {
            "users:manage",
            "settings:manage",
            "branches:manage",
            "data:import",
            "plans:prepare",
            "plans:approve",
            "analytics:read",
            "investigations:create",
            "reports:create",
            "reports:read",
            "audit:read_organization",
            "audit:read_own",
        }
    ),
    "bank_analyst": frozenset(
        {
            "data:import",
            "plans:prepare",
            "analytics:read",
            "investigations:create",
            "reports:create",
            "reports:read",
            "audit:read_own",
        }
    ),
    "branch_manager": frozenset(
        {
            "analytics:read",
            "investigations:create",
            "reports:create",
            "reports:read",
        }
    ),
    "viewer": frozenset({"analytics:read", "reports:read"}),
}


def permissions_for(assignment: AccessAssignment) -> frozenset[str]:
    checked = AccessAssignment.model_validate(assignment)
    return frozenset(checked.permissions).union(*(ROLE_PERMISSIONS[role] for role in checked.roles))


@dataclass(frozen=True)
class EffectiveAccess:
    organization_id: UUID
    user_id: UUID
    authorization_version: int
    roles: frozenset[str]
    branch_ids: frozenset[UUID]
    permissions: frozenset[str]

    def allows(self, capability: str, branches: tuple[UUID, ...] = ()) -> bool:
        if not isinstance(capability, str) or capability not in self.permissions:
            return False
        if not isinstance(branches, tuple) or len(branches) > 1000:
            return False
        if any(not isinstance(branch, UUID) for branch in branches):
            return False
        if capability in SCOPED:
            return bool(branches) and set(branches).issubset(self.branch_ids)
        return not branches
