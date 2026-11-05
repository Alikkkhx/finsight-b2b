"""Allowlisted immutable audit contracts without PostgreSQL or simulated success writes."""

from uuid import uuid4

import pytest
from app.modules.audit.schemas import AuditEvent, AuditMetadata
from pydantic import ValidationError


def payload():
    return dict(
        organization_id=uuid4(),
        actor_kind="system",
        action="user.update",
        resource_type="user",
        resource_id=uuid4(),
        outcome="succeeded",
        request_id=uuid4(),
    )


def test_audit_contract_roundtrip_and_defaults():
    event = AuditEvent(**payload())
    assert event.metadata.model_dump(mode="json", exclude_none=True) == {"changed_fields": []}
    assert AuditEvent.model_validate_json(event.model_dump_json()) == event
    with pytest.raises(ValidationError):
        event.outcome = "denied"
    with pytest.raises(ValidationError):
        event.metadata.reason_code = "NOT_AUTHORIZED"


@pytest.mark.parametrize(
    "field,value",
    [
        ("email", "synthetic-private@example.com"),
        ("password", "synthetic-password-marker"),
        ("token", "synthetic-token-marker"),
        ("message", "synthetic-raw-payload-marker"),
    ],
)
def test_no_free_text_or_extra_metadata_fields(field, value):
    with pytest.raises(ValidationError) as error:
        AuditMetadata(**{field: value})
    assert value not in str(error.value)


@pytest.mark.parametrize(
    "changes",
    [
        {"action": "login.success"},
        {"resource_type": "secret table"},
        {"outcome": "maybe"},
        {"actor_kind": "user"},
        {"actor_id": uuid4()},
        {"actor_kind": "anonymous"},
        {"request_id": "not-a-uuid"},
        {"organization_id": None},
        {"metadata": {"reason_code": "arbitrary reason"}},
        {"metadata": {"changed_fields": ("status", "status")}},
        {"metadata": {"changed_fields": ("raw_payload",)}},
        {"metadata": {"changed_fields": ("status",) * 7}},
        {"metadata": {"reason_code": "NOT_AUTHORIZED"}},
        {"action": "access.check", "outcome": "denied"},
    ],
)
def test_inconsistent_or_unsupported_contract_is_rejected(changes):
    with pytest.raises(ValidationError):
        AuditEvent(**(payload() | changes))


def test_anonymous_denial_has_no_fabricated_actor():
    event = AuditEvent(
        **(
            payload()
            | dict(
                actor_kind="anonymous",
                action="access.check",
                outcome="denied",
                metadata=AuditMetadata(reason_code="NOT_AUTHENTICATED"),
            )
        )
    )
    assert event.actor_id is None
    assert event.metadata.reason_code == "NOT_AUTHENTICATED"
