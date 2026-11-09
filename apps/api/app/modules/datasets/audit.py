"""Record a dataset access denial without referencing the hidden resource."""

from uuid import UUID

from sqlalchemy import Engine

from app.modules.audit.schemas import AuditEvent, AuditMetadata
from app.modules.audit.service import record_denial
from app.modules.auth.access.policy import EffectiveAccess


def record_dataset_denial(engine: Engine, access: EffectiveAccess, request_id: UUID) -> None:
    record_denial(
        engine,
        AuditEvent(
            organization_id=access.organization_id,
            actor_kind="user",
            actor_id=access.user_id,
            action="access.check",
            resource_type="organization",
            resource_id=access.organization_id,
            outcome="denied",
            request_id=request_id,
            metadata=AuditMetadata(reason_code="NOT_AUTHORIZED"),
        ),
    )
