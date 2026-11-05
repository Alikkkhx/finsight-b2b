"""Independent role matrix and fail-closed scope/command oracles, without a database."""

from uuid import UUID, uuid4

import pytest
from app.modules.auth.access.policy import EffectiveAccess, permissions_for
from app.modules.auth.access.repository import lock_key
from app.modules.auth.access.schemas import AccessAssignment, AccessChange
from pydantic import ValidationError

# Expected policy transcribed from specification section 6, not the implementation registry.
MATRIX = {
    "organization_admin": {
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
    },
    "bank_analyst": {
        "data:import",
        "plans:prepare",
        "analytics:read",
        "investigations:create",
        "reports:create",
        "reports:read",
        "audit:read_own",
    },
    "branch_manager": {"analytics:read", "investigations:create", "reports:create", "reports:read"},
    "viewer": {"analytics:read", "reports:read"},
}


@pytest.mark.parametrize("role,expected", MATRIX.items())
def test_independent_role_matrix(role, expected):
    assert permissions_for(AccessAssignment(roles=(role,))) == expected
    assert "customer_evidence:read" not in expected


def test_union_requires_explicit_customer_permission():
    plan = AccessAssignment(
        roles=("viewer", "bank_analyst"), permissions=("customer_evidence:read",)
    )
    assert permissions_for(plan) == MATRIX["bank_analyst"] | {"customer_evidence:read"}
    assert permissions_for(AccessAssignment()) == frozenset()
    assert "users:manage" not in permissions_for(plan)


@pytest.mark.parametrize(
    "changes",
    [
        {"roles": ("platform_admin",)},
        {"roles": ("viewer", "viewer")},
        {"roles": ("viewer",), "permissions": ("customer_evidence:read",)},
        {"roles": ("viewer",), "permissions": ("users:manage",)},
        {"roles": ("branch_manager",), "scope_mode": "all"},
        {"roles": ("branch_manager", "bank_analyst"), "scope_mode": "all"},
        {"roles": ("organization_admin",), "scope_mode": "all"},
        {"roles": ("organization_admin",), "branch_ids": (uuid4(),)},
        {"roles": ("viewer",), "scope_mode": "all", "branch_ids": (uuid4(),)},
        {"roles": (), "branch_ids": (uuid4(),)},
        {"roles": (), "scope_mode": "all"},
        {"roles": ("viewer",), "branch_ids": ("untrusted-id",)},
        {"roles": ["viewer"]},
        {"roles": ("viewer",), "scope_mode": "ALL"},
        {"roles": ("viewer",), "branch_ids": tuple(uuid4() for _ in range(1001))},
        {"email": "synthetic-private@example.com"},
    ],
)
def test_invalid_assignments_are_rejected_without_echo(changes):
    with pytest.raises(ValidationError) as error:
        AccessAssignment(**changes)
    assert "synthetic-private@example.com" not in str(error.value)


def test_duplicate_branch_grants_and_forged_models_are_rejected():
    branch = uuid4()
    with pytest.raises(ValidationError):
        AccessAssignment(roles=("viewer",), branch_ids=(branch, branch))
    forged = AccessAssignment.model_construct(roles=("platform_admin",))
    with pytest.raises(ValidationError):
        permissions_for(forged)


def test_frozen_command_and_version_precondition():
    values = dict(
        organization_id=uuid4(),
        actor_id=uuid4(),
        target_user_id=uuid4(),
        request_id=uuid4(),
        expected_authorization_version=1,
        assignment=AccessAssignment(roles=("viewer",)),
    )
    command = AccessChange(**values)
    assert AccessChange.model_validate_json(command.model_dump_json()) == command
    with pytest.raises(ValidationError):
        command.assignment.roles = ("organization_admin",)
    for version in (True, 0, -1, "1", 9223372036854775808, None):
        with pytest.raises(ValidationError):
            AccessChange(**(values | {"expected_authorization_version": version}))


def test_scope_is_explicit_complete_and_does_not_expand_for_detail():
    branch, hidden = uuid4(), uuid4()
    access = EffectiveAccess(
        uuid4(),
        uuid4(),
        1,
        frozenset({"bank_analyst"}),
        frozenset({branch}),
        frozenset({"analytics:read", "customer_evidence:read"}),
    )
    for capability in ("analytics:read", "customer_evidence:read"):
        assert access.allows(capability, (branch,))
        for scope in ((), (hidden,), (branch, hidden), (str(branch),), [branch]):
            assert not access.allows(capability, scope)
    for capability in ("users:manage", "arbitrary:sql", [], None):
        assert not access.allows(capability, (branch,))


def test_administrative_permissions_cannot_be_used_as_branch_permissions():
    branch = uuid4()
    access = EffectiveAccess(
        uuid4(),
        uuid4(),
        1,
        frozenset({"organization_admin"}),
        frozenset({branch}),
        frozenset({"users:manage"}),
    )
    assert access.allows("users:manage")
    assert not access.allows("users:manage", (branch,))


@pytest.mark.parametrize(
    "identifier,expected",
    [
        ("00000000-0000-0000-0000-000000000001", 7146023538957581984),
        ("12345678-1234-5678-1234-567812345678", -2054833494112389112),
    ],
)
def test_stable_namespaced_advisory_key_contract(identifier, expected):
    assert lock_key(UUID(identifier)) == expected
