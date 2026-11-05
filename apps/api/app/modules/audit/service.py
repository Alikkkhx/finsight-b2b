"""Audit writes with explicit transaction ownership and safe, non-silent failures."""

from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import Engine, insert, text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError

from app.db.tenant import tenant_transaction
from app.modules.audit.models import AuditLog
from app.modules.audit.schemas import AuditEvent


class AuditWriteError(RuntimeError):
    """An audit write did not complete; callers must never treat it as recorded."""


def _validated(event: AuditEvent, outcome: str) -> AuditEvent:
    if not isinstance(event, AuditEvent):
        raise ValueError("Expected a typed audit event")
    checked = AuditEvent.model_validate(event.model_dump(mode="python", warnings=False))
    if checked.outcome != outcome:
        raise ValueError("Unexpected audit outcome")
    return checked


def _insert(connection: Connection, event: AuditEvent) -> UUID:
    if not connection.in_transaction() or connection.connection.driver_connection.autocommit:
        raise ValueError("An explicit tenant transaction is required")
    current = connection.scalar(text("SELECT current_setting('app.organization_id', true)"))
    if current != str(event.organization_id):
        raise ValueError("Audit context does not match transaction")
    values = event.model_dump(exclude={"metadata"})
    values["metadata"] = event.metadata.model_dump(mode="json", exclude_none=True)
    return connection.scalar(insert(AuditLog.__table__).values(**values).returning(AuditLog.id))


def record_success(connection: Connection, event: AuditEvent) -> UUID:
    """Append inside the caller's tenant transaction; never commit independently.

    All audit failures roll back that transaction, including validation failures,
    so catching AuditWriteError cannot accidentally commit an unaudited mutation.
    The returned id is durable only after the caller's transaction commits.
    """
    try:
        return _insert(connection, _validated(event, "succeeded"))
    except SQLAlchemyError, ValidationError, ValueError, TypeError:
        try:
            connection.rollback()
        except SQLAlchemyError:
            connection.invalidate()
        raise AuditWriteError("Audit write failed") from None


def record_denial(engine: Engine, event: AuditEvent) -> UUID:
    """Use a separate connection/transaction; preserve denial after business rollback.

    References must already be committed. Prefer calling after business rollback;
    FK locks/uncommitted references may otherwise block or fail. DB waits are bounded.
    No retry or best-effort success is fabricated when the journal is unavailable.
    """
    try:
        checked = _validated(event, "denied")
        with tenant_transaction(engine, checked.organization_id) as connection:
            connection.execute(text("SET LOCAL lock_timeout = '1s'"))
            connection.execute(text("SET LOCAL statement_timeout = '3s'"))
            result = _insert(connection, checked)
        return result
    except SQLAlchemyError, ValidationError, ValueError, TypeError:
        raise AuditWriteError("Audit write failed") from None
