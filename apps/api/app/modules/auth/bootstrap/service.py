"""Operator-only new-tenant transaction. Never promotes or resets an existing account."""

from uuid import uuid4

from pydantic import SecretStr, ValidationError
from sqlalchemy import Engine, insert, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.db.tenant import tenant_transaction
from app.modules.audit.schemas import AuditEvent, AuditMetadata
from app.modules.audit.service import AuditWriteError, record_success
from app.modules.auth.access.models import Role, UserRole, UserScope
from app.modules.auth.access.repository import lock_organization
from app.modules.auth.bootstrap.schemas import BootstrapResult, BootstrapSpec
from app.modules.auth.models import User
from app.modules.auth.passwords import hash_password
from app.modules.organizations.models import Organization


class BootstrapError(RuntimeError):
    """Safe failure; does not assert that an unacknowledged commit was rolled back."""


class BootstrapConflict(BootstrapError):
    def __init__(self):
        super().__init__("Organization already exists; bootstrap made no changes")


class BootstrapInputError(BootstrapError):
    def __init__(self):
        super().__init__("Invalid bootstrap input")


def bootstrap_organization(
    engine: Engine, spec: BootstrapSpec, password: SecretStr
) -> BootstrapResult:
    """Create only fresh UUIDs under the migrator role, with atomic initial rights/audit.

    Callers hold an operator credential, not an authenticated bank-user capability.
    No lookup/recovery/update path for existing tenants is provided here.
    """
    try:
        if not isinstance(engine, Engine) or not engine.hide_parameters or engine.echo:
            raise ValueError("Invalid bootstrap engine")
        if not isinstance(spec, BootstrapSpec) or not isinstance(password, SecretStr):
            raise ValueError("Invalid bootstrap input")
        checked = BootstrapSpec.model_validate(spec.model_dump(mode="python", warnings=False))
    except ValidationError, ValueError, TypeError:
        raise BootstrapInputError() from None

    organization_id, user_id, request_id = uuid4(), uuid4(), uuid4()
    try:
        with tenant_transaction(
            engine.execution_options(isolation_level="READ COMMITTED"), organization_id
        ) as connection:
            connection.execute(text("SET LOCAL lock_timeout='3s'"))
            connection.execute(text("SET LOCAL statement_timeout='10s'"))
            if connection.scalar(text("SELECT current_user")) != "finsight_migrator":
                raise BootstrapError("Privileged bootstrap connection required")
            # Hash before any row is inserted/locked; never send plaintext to PostgreSQL.
            try:
                encoded = hash_password(password.get_secret_value())
            except ValueError:
                raise BootstrapInputError() from None
            connection.execute(
                insert(Organization).values(
                    id=organization_id,
                    slug=checked.organization_slug,
                    name=checked.organization_name,
                )
            )
            lock_organization(connection, organization_id)
            connection.execute(
                insert(User).values(
                    id=user_id,
                    organization_id=organization_id,
                    normalized_email=checked.admin_email,
                    password_hash=encoded,
                    status="active",
                )
            )
            connection.execute(
                insert(Role).values(
                    organization_id=organization_id,
                    code="organization_admin",
                )
            )
            connection.execute(
                insert(UserRole).values(
                    organization_id=organization_id,
                    user_id=user_id,
                    role_code="organization_admin",
                )
            )
            connection.execute(
                insert(UserScope).values(
                    organization_id=organization_id,
                    user_id=user_id,
                    scope_mode="assigned",
                )
            )
            audit_id = record_success(
                connection,
                AuditEvent(
                    organization_id=organization_id,
                    actor_kind="system",
                    action="user.create",
                    resource_type="user",
                    resource_id=user_id,
                    outcome="succeeded",
                    request_id=request_id,
                    metadata=AuditMetadata(
                        changed_fields=("normalized_email", "password", "roles", "status")
                    ),
                ),
            )
        return BootstrapResult(organization_id, user_id, request_id, audit_id)
    except BootstrapError:
        raise
    except IntegrityError as error:
        if (
            getattr(error.orig, "sqlstate", None) == "23505"
            and getattr(getattr(error.orig, "diag", None), "constraint_name", None)
            == "uq_organizations_slug"
        ):
            raise BootstrapConflict() from None
        raise BootstrapError(
            "Bootstrap did not confirm success; check the operator environment"
        ) from None
    except SQLAlchemyError, AuditWriteError, ValueError, TypeError, RuntimeError:
        raise BootstrapError(
            "Bootstrap did not confirm success; check the operator environment"
        ) from None
