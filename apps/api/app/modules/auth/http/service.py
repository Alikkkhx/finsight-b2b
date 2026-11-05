"""Verify credentials and issue a fresh session in the same tenant transaction."""

from uuid import UUID, uuid4

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.logging import event
from app.db.tenant import tenant_transaction
from app.modules.audit.schemas import AuditEvent, AuditMetadata
from app.modules.audit.service import AuditWriteError, record_denial
from app.modules.auth.access.repository import lock_access_read
from app.modules.auth.http.limiter import RateLimited
from app.modules.auth.models import User
from app.modules.auth.passwords import verify_password
from app.modules.auth.sessions.errors import SessionDenied, SessionError
from app.modules.auth.sessions.schemas import SessionSubject
from app.modules.auth.sessions.service import create_session_in_transaction
from app.modules.organizations.models import Organization


def login(resources, payload, request_id: UUID):
    resources.limiter.consume("login_account", payload.organization_slug + "\0" + payload.email)
    if not resources.password_slots.acquire(blocking=False):
        raise RateLimited(1)
    org = None
    attempted_user = uuid4()
    try:
        engine = resources.engine.execution_options(isolation_level="READ COMMITTED")
        with engine.begin() as c:
            c.execute(text("SET LOCAL statement_timeout='3s'"))
            org = c.scalar(
                text("SELECT app.resolve_auth_organization(:slug)"),
                {"slug": payload.organization_slug},
            )
        if org is None:
            verify_password(payload.password.get_secret_value(), resources.dummy_hash)
            raise SessionDenied()
        with tenant_transaction(engine, org) as c:
            c.execute(text("SET LOCAL lock_timeout='3s'"))
            c.execute(text("SET LOCAL statement_timeout='10s'"))
            if not lock_access_read(c, org):
                raise SessionError()
            row = c.execute(
                select(
                    User.id,
                    User.password_hash,
                    User.status,
                    User.authorization_version,
                    Organization.status.label("org_status"),
                )
                .join(Organization, Organization.id == User.organization_id)
                .where(User.organization_id == org, User.normalized_email == payload.email)
            ).one_or_none()
            if row is not None:
                attempted_user = row.id
            encoded = resources.dummy_hash if row is None else row.password_hash
            matched = verify_password(payload.password.get_secret_value(), encoded)
            if not matched or row is None or row.status != "active" or row.org_status != "active":
                raise SessionDenied()
            result = create_session_in_transaction(
                c,
                SessionSubject(
                    organization_id=org,
                    user_id=row.id,
                    expected_authorization_version=row.authorization_version,
                    request_id=request_id,
                ),
                resources.codec,
            )
        return result
    except SessionDenied:
        try:
            if org is not None:
                record_denial(
                    engine,
                    AuditEvent(
                        organization_id=org,
                        actor_kind="anonymous",
                        action="access.check",
                        resource_type="user",
                        resource_id=attempted_user,
                        outcome="denied",
                        request_id=request_id,
                        metadata=AuditMetadata(reason_code="NOT_AUTHENTICATED"),
                    ),
                )
            event("authentication_denied", request_id=str(request_id), code="NOT_AUTHENTICATED")
        except AuditWriteError:
            raise SessionError() from None
        raise
    except SQLAlchemyError, AuditWriteError:
        raise SessionError() from None
    finally:
        resources.password_slots.release()
