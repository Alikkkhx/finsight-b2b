"""Fresh DB authorization and serialized, audited control-plane mutations."""

from dataclasses import dataclass
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Engine, text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError

from app.db.tenant import tenant_transaction
from app.modules.audit.schemas import AuditEvent, AuditMetadata
from app.modules.audit.service import AuditWriteError, record_denial, record_success
from app.modules.auth.access import repository as repo
from app.modules.auth.access.policy import Capability, EffectiveAccess, permissions_for
from app.modules.auth.access.schemas import AccessAssignment, AccessChange, AccessSubject


class AccessControlError(RuntimeError):
    """Safe infrastructure/contract failure; never treat as permission granted."""


class AccessDenied(AccessControlError):
    def __init__(self, reason="NOT_AUTHORIZED"):
        super().__init__("Access denied")
        self.reason = reason


class AccessTargetMissing(AccessDenied):
    """Target absent in the authorized organization."""


class AccessConflict(AccessControlError):
    def __init__(self):
        super().__init__("Access update conflict")


@dataclass(frozen=True)
class AccessMutationResult:
    target_user_id: UUID
    authorization_version: int
    changed: bool
    audit_id: UUID | None


def _load_access(connection: Connection, organization_id: UUID, user_id: UUID) -> EffectiveAccess:
    """Caller already holds the organization read/write lock."""
    try:
        user = repo.user_record(connection, organization_id, user_id)
        if user is None or user.status != "active" or user.organization_status != "active":
            raise AccessDenied()
        plan = repo.assignment(connection, organization_id, user_id)
        available = repo.branches(connection, organization_id)
        if not set(plan.branch_ids).issubset(available):
            raise AccessDenied()
        resolved = (
            available
            if "organization_admin" in plan.roles or plan.scope_mode == "all"
            else frozenset(plan.branch_ids)
        )
        return EffectiveAccess(
            organization_id,
            user_id,
            user.authorization_version,
            frozenset(plan.roles),
            resolved,
            permissions_for(plan),
        )
    except ValidationError:
        raise AccessDenied() from None
    except SQLAlchemyError:
        raise AccessControlError("Access check failed") from None


def current_access(connection: Connection, organization_id: UUID, user_id: UUID) -> EffectiveAccess:
    """Hold a coherent fresh authorization view until caller commit/rollback.

    READ COMMITTED only. A shared transaction try-lock fails closed during a control-plane
    write instead of assembling roles/grants from different commits. No authentication,
    caching, commit or denial audit here. Do not retain the result across transactions.
    """
    try:
        if not isinstance(organization_id, UUID) or not isinstance(user_id, UUID):
            raise AccessDenied()
        if not connection.in_transaction() or connection.connection.driver_connection.autocommit:
            raise AccessDenied()
        if connection.get_isolation_level() != "READ COMMITTED":
            raise AccessDenied()
        if connection.scalar(text("SELECT current_setting('app.organization_id',true)")) != str(
            organization_id
        ):
            raise AccessDenied()
        if not repo.lock_access_read(connection, organization_id):
            raise AccessControlError("Access check failed")
        return _load_access(connection, organization_id, user_id)
    except SQLAlchemyError:
        raise AccessControlError("Access check failed") from None


def require_access(
    connection: Connection,
    organization_id: UUID,
    user_id: UUID,
    capability: Capability,
    branch_ids: tuple[UUID, ...] = (),
) -> EffectiveAccess:
    access = current_access(connection, organization_id, user_id)
    if not access.allows(capability, branch_ids):
        raise AccessDenied()
    return access


def _changed_fields(before: AccessAssignment, after: AccessAssignment) -> tuple[str, ...]:
    fields = []
    if set(before.roles) != set(after.roles):
        fields.append("roles")
    if before.scope_mode != after.scope_mode or set(before.branch_ids) != set(after.branch_ids):
        fields.append("branch_grants")
    if set(before.permissions) != set(after.permissions):
        fields.append("permissions")
    return tuple(fields)


def _event(
    subject: AccessSubject, *, denied: bool, known_actor=True, fields=(), reason="NOT_AUTHORIZED"
):
    return AuditEvent(
        organization_id=subject.organization_id,
        actor_kind=("user" if known_actor else "anonymous"),
        actor_id=(subject.actor_id if known_actor else None),
        action=("access.check" if denied else "user.update"),
        resource_type="user",
        resource_id=subject.target_user_id,
        outcome=("denied" if denied else "succeeded"),
        request_id=subject.request_id,
        metadata=AuditMetadata(changed_fields=fields, reason_code=(reason if denied else None)),
    )


def mutate_access_in_transaction(
    connection: Connection, subject: AccessSubject, *, plan: AccessAssignment | None
) -> AccessMutationResult:
    """Apply a checked command under the caller's exclusive organization lock."""
    org, target_id = subject.organization_id, subject.target_user_id
    target = repo.user_record(connection, org, target_id)
    if target is None:
        raise AccessTargetMissing()
    if target.authorization_version != subject.expected_authorization_version:
        raise AccessConflict()
    previous = repo.assignment(connection, org, target_id)
    if plan is None:
        fields = ("status",) if target.status != "inactive" else ()
        loses_admin = True
    else:
        if not set(plan.branch_ids).issubset(repo.branches(connection, org)):
            raise AccessDenied()
        fields = _changed_fields(previous, plan)
        loses_admin = "organization_admin" not in plan.roles
    if (
        target.status == "active"
        and "organization_admin" in previous.roles
        and loses_admin
        and repo.active_admins(connection, org) <= 1
    ):
        raise AccessDenied("INVALID_STATE")
    if not fields:
        return AccessMutationResult(target_id, target.authorization_version, False, None)
    if plan is not None:
        repo.replace(connection, org, target_id, plan)
    version = repo.bump_version(
        connection,
        org,
        target_id,
        expected_version=subject.expected_authorization_version,
        deactivate=plan is None,
    )
    if version is None:
        raise AccessConflict()
    audit_id = record_success(connection, _event(subject, denied=False, fields=fields))
    return AccessMutationResult(target_id, version, True, audit_id)


def _mutate(engine: Engine, command: AccessSubject, *, deactivate: bool) -> AccessMutationResult:
    expected_type = AccessSubject if deactivate else AccessChange
    try:
        if not isinstance(command, expected_type) or not isinstance(engine, Engine):
            raise ValueError("Invalid access command")
        subject = expected_type.model_validate(command.model_dump(mode="python", warnings=False))
    except ValidationError, ValueError, TypeError:
        raise AccessControlError("Access update failed") from None
    known_org = known_actor = False
    try:
        # Enforce fresh snapshots after the tenant mutex, even for a differently configured engine.
        scoped_engine = engine.execution_options(isolation_level="READ COMMITTED")
        with tenant_transaction(scoped_engine, subject.organization_id) as connection:
            connection.execute(text("SET LOCAL lock_timeout='3s'"))
            connection.execute(text("SET LOCAL statement_timeout='10s'"))
            known_org = repo.lock_organization(connection, subject.organization_id)
            known_actor = (
                repo.user_record(connection, subject.organization_id, subject.actor_id) is not None
            )
            actor_access = _load_access(connection, subject.organization_id, subject.actor_id)
            if not actor_access.allows("users:manage"):
                raise AccessDenied()
            return mutate_access_in_transaction(
                connection, subject, plan=None if deactivate else subject.assignment
            )
    except (AccessDenied, AccessConflict) as error:
        # The business transaction has exited/rolled back before the independent journal commit.
        if known_org:
            try:
                record_denial(
                    scoped_engine,
                    _event(
                        subject,
                        denied=True,
                        known_actor=known_actor,
                        reason=error.reason if isinstance(error, AccessDenied) else "INVALID_STATE",
                    ),
                )
            except AuditWriteError:
                raise AccessControlError("Access update failed") from None
        raise
    except SQLAlchemyError, AuditWriteError, ValidationError, ValueError, TypeError:
        raise AccessControlError("Access update failed") from None


def replace_user_access(engine: Engine, command: AccessChange) -> AccessMutationResult:
    """Replace the complete assignment, with version precondition and atomic audit."""
    return _mutate(engine, command, deactivate=False)


def deactivate_user(engine: Engine, command: AccessSubject) -> AccessMutationResult:
    """Revoke access through account deactivation."""
    return _mutate(engine, command, deactivate=True)
