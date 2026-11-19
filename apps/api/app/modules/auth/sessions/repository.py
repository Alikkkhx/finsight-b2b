"""Tenant predicates and locks; no commits, token policy or authentication decisions."""

from hashlib import sha256
from uuid import UUID

from sqlalchemy import func, insert, select, text, update
from sqlalchemy.engine import Connection

from app.modules.auth.sessions.models import AuthSession, RefreshToken


def session_lock_key(session: UUID) -> int:
    return int.from_bytes(
        sha256(b"finsight.session.v1\0" + session.bytes).digest()[:8], signed=True
    )


def lock_session(c: Connection, session: UUID, *, shared=False) -> bool:
    if shared:
        return c.scalar(
            text("SELECT pg_try_advisory_xact_lock_shared(CAST(:key AS bigint))"),
            {"key": session_lock_key(session)},
        )
    c.execute(
        text("SELECT pg_advisory_xact_lock(CAST(:key AS bigint))"),
        {"key": session_lock_key(session)},
    )
    return True


def session_record(c: Connection, org: UUID, session: UUID, *, update_lock=False):
    query = select(AuthSession.__table__).where(
        AuthSession.organization_id == org, AuthSession.id == session
    )
    if update_lock:
        query = query.with_for_update()
    return c.execute(query).mappings().one_or_none()


def refresh_record(c: Connection, org: UUID, session: UUID, token: UUID):
    return (
        c.execute(
            select(RefreshToken.__table__).where(
                RefreshToken.organization_id == org,
                RefreshToken.session_id == session,
                RefreshToken.id == token,
            )
        )
        .mappings()
        .one_or_none()
    )


def add_refresh(c: Connection, org: UUID, session: UUID, token: UUID, digest: str, now):
    c.execute(
        insert(RefreshToken).values(
            id=token, organization_id=org, session_id=session, secret_hash=digest, created_at=now
        )
    )


def consume(c: Connection, org: UUID, session: UUID, token: UUID, now):
    return (
        c.execute(
            update(RefreshToken)
            .where(
                RefreshToken.organization_id == org,
                RefreshToken.session_id == session,
                RefreshToken.id == token,
                RefreshToken.consumed_at.is_(None),
            )
            # Persist the security effect even if wall time stepped behind creation.
            .values(consumed_at=func.greatest(RefreshToken.created_at, now))
        ).rowcount
        == 1
    )


def revoke(c: Connection, org: UUID, session: UUID, now, reason: str):
    return (
        c.execute(
            update(AuthSession)
            .where(
                AuthSession.organization_id == org,
                AuthSession.id == session,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=func.greatest(AuthSession.created_at, now), revocation_reason=reason)
        ).rowcount
        == 1
    )
