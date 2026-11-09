"""Organization staff management under a fresh authenticated transaction."""

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Literal
from uuid import UUID, uuid4

from pydantic import SecretStr, ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.modules.audit.schemas import AuditEvent, AuditMetadata
from app.modules.audit.service import AuditWriteError, record_denial, record_success
from app.modules.auth.access import repository as repo
from app.modules.auth.access.schemas import AccessAssignment, AccessSubject
from app.modules.auth.access.service import (
    AccessConflict,
    AccessControlError,
    AccessDenied,
    mutate_access_in_transaction,
)
from app.modules.auth.emails import normalize_email
from app.modules.auth.models import User
from app.modules.auth.passwords import hash_password
from app.modules.auth.sessions.schemas import AuthenticatedContext
from app.modules.auth.sessions.service import authenticated_transaction


class StaffInputError(ValueError):
    def __init__(self):
        super().__init__("Invalid staff input")


@dataclass(frozen=True)
class StaffMember:
    id: UUID
    email: str
    status: Literal["active", "inactive"]
    authorization_version: int
    assignment: AccessAssignment


_STAFF_FIELDS = (User.id, User.normalized_email, User.status, User.authorization_version)


@contextmanager
def staff_transaction(engine, access_token, codec, request_id, *, write=False, target_user_id=None):
    """Keep session proof, actor rights and business work under the same tenant lock."""
    actor = None
    try:
        if write:
            # A session without staff rights must never take the tenant's exclusive lock.
            with authenticated_transaction(engine, access_token, codec) as context:
                actor = context.access
                if not actor.allows("users:manage"):
                    raise AccessDenied()
            actor = None

        # Revalidate the session and capability under the write lock.
        with authenticated_transaction(engine, access_token, codec, write_access=write) as context:
            actor = context.access
            if not actor.allows("users:manage"):
                raise AccessDenied()
            yield context
    except (AccessDenied, AccessConflict, StaffInputError) as error:
        if actor is not None:
            reason = "VALIDATION_FAILED"
            if isinstance(error, AccessDenied):
                reason = error.reason
            elif isinstance(error, AccessConflict):
                reason = "INVALID_STATE"
            try:
                record_denial(
                    engine,
                    AuditEvent(
                        organization_id=actor.organization_id,
                        actor_kind="user",
                        actor_id=actor.user_id,
                        action="access.check",
                        resource_type="user" if target_user_id else "organization",
                        resource_id=target_user_id or actor.organization_id,
                        outcome="denied",
                        request_id=request_id,
                        metadata=AuditMetadata(reason_code=reason),
                    ),
                )
            except AuditWriteError:
                raise AccessControlError("Staff audit failed") from None
        raise
    except SQLAlchemyError, AuditWriteError, ValidationError:
        raise AccessControlError("Staff operation failed") from None


def list_staff(
    context: AuthenticatedContext, *, limit: int, after: UUID | None
) -> tuple[list[StaffMember], UUID | None]:
    if not 1 <= limit <= 100:
        raise StaffInputError()
    connection, org = context.connection, context.access.organization_id
    query = select(*_STAFF_FIELDS).where(User.organization_id == org)
    if after is not None:
        query = query.where(User.id > after)
    rows = connection.execute(query.order_by(User.id).limit(limit + 1)).all()
    page = rows[:limit]
    assignments = repo.assignments(connection, org, tuple(row.id for row in page))
    items = [StaffMember(*row, assignments[row.id]) for row in page]
    return items, items[-1].id if len(rows) > limit else None


def create_staff(
    context: AuthenticatedContext,
    email: str,
    password: SecretStr,
    assignment: AccessAssignment,
    request_id: UUID,
) -> StaffMember:
    connection, actor = context.connection, context.access
    org = actor.organization_id
    if not assignment.roles:
        raise StaffInputError()
    if not set(assignment.branch_ids).issubset(repo.branches(connection, org)):
        raise AccessDenied()
    try:
        normalized = normalize_email(email)
        password_hash = hash_password(password.get_secret_value())
    except ValueError:
        raise StaffInputError() from None
    except RuntimeError:
        raise AccessControlError("Staff password hashing failed") from None

    user_id = uuid4()
    row = connection.execute(
        insert(User)
        .values(
            id=user_id,
            organization_id=org,
            normalized_email=normalized,
            password_hash=password_hash,
            status="active",
        )
        .on_conflict_do_nothing(constraint="uq_users_organization_id_normalized_email")
        .returning(*_STAFF_FIELDS)
    ).one_or_none()
    if row is None:
        raise AccessConflict()
    repo.replace(connection, org, user_id, assignment)
    record_success(
        connection,
        AuditEvent(
            organization_id=org,
            actor_kind="user",
            actor_id=actor.user_id,
            action="user.create",
            resource_type="user",
            resource_id=user_id,
            outcome="succeeded",
            request_id=request_id,
            metadata=AuditMetadata(
                changed_fields=(
                    "normalized_email",
                    "password",
                    "status",
                    "roles",
                    "branch_grants",
                    "permissions",
                )
            ),
        ),
    )
    return StaffMember(*row, repo.assignment(connection, org, user_id))


def _update_staff(
    context: AuthenticatedContext,
    target_user_id: UUID,
    assignment: AccessAssignment | None,
    expected_version: int,
    request_id: UUID,
) -> StaffMember:
    connection, actor = context.connection, context.access
    org = actor.organization_id
    subject = AccessSubject(
        organization_id=org,
        actor_id=actor.user_id,
        target_user_id=target_user_id,
        request_id=request_id,
        expected_authorization_version=expected_version,
    )
    mutate_access_in_transaction(connection, subject, plan=assignment)
    row = connection.execute(
        select(*_STAFF_FIELDS).where(User.organization_id == org, User.id == target_user_id)
    ).one()
    return StaffMember(*row, repo.assignment(connection, org, target_user_id))


def change_staff_access(
    context: AuthenticatedContext,
    target_user_id: UUID,
    assignment: AccessAssignment,
    expected_version: int,
    request_id: UUID,
) -> StaffMember:
    return _update_staff(context, target_user_id, assignment, expected_version, request_id)


def deactivate_staff(
    context: AuthenticatedContext, target_user_id: UUID, expected_version: int, request_id: UUID
) -> StaffMember:
    return _update_staff(context, target_user_id, None, expected_version, request_id)
