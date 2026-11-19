"""Transaction-owned session lifecycle with fresh authorization and atomic security effects."""

import hmac
from contextlib import contextmanager
from datetime import timedelta
from uuid import uuid4

from pydantic import SecretStr, ValidationError
from sqlalchemy import Engine, insert, text
from sqlalchemy.exc import SQLAlchemyError

from app.db.tenant import tenant_transaction
from app.modules.audit.schemas import AuditEvent, AuditMetadata
from app.modules.audit.service import AuditWriteError, record_denial, record_success
from app.modules.auth.access import repository as access_repo
from app.modules.auth.access.service import AccessControlError, AccessDenied, current_access
from app.modules.auth.sessions import repository as repo
from app.modules.auth.sessions.errors import SessionDenied, SessionError
from app.modules.auth.sessions.models import AuthSession
from app.modules.auth.sessions.schemas import (
    AuthenticatedContext,
    SessionBinding,
    SessionSubject,
    SessionTokens,
)
from app.modules.auth.sessions.tokens import (
    FAMILY_SECONDS,
    TokenCodec,
    new_refresh,
    parse_refresh,
    refresh_digest,
)


def _engine(engine: Engine) -> Engine:
    if not isinstance(engine, Engine) or not engine.hide_parameters or engine.echo:
        raise SessionError()
    return engine.execution_options(isolation_level="READ COMMITTED")


def _setup(c):
    c.execute(text("SET LOCAL lock_timeout='3s'"))
    c.execute(text("SET LOCAL statement_timeout='10s'"))


def _now(c):
    return c.scalar(text("SELECT clock_timestamp()"))


def _event(org, user, session, request, action, *, system=False):
    return AuditEvent(
        organization_id=org,
        actor_kind="system" if system else "user",
        actor_id=None if system else user,
        action=action,
        resource_type="session",
        resource_id=session,
        outcome="succeeded",
        request_id=request,
    )


def _denial(engine, org, session, request):
    record_denial(
        engine,
        AuditEvent(
            organization_id=org,
            actor_kind="anonymous",
            action="access.check",
            resource_type="session",
            resource_id=session,
            outcome="denied",
            request_id=request,
            metadata=AuditMetadata(reason_code="NOT_AUTHENTICATED"),
        ),
    )


def _pair(c, codec, org, user, session, version, now, expiry):
    refresh = new_refresh(org, session)
    parsed = parse_refresh(refresh)
    access = codec.issue_access(org, user, session, version, now, expiry)
    try:
        # Do not commit a pair the API cannot yet accept (e.g. DB clock ahead).
        codec.decode_access(access)
    except SessionDenied:
        raise SessionError() from None
    repo.add_refresh(c, org, session, parsed.token_id, refresh_digest(refresh), now)
    return SessionTokens(org, user, session, access, refresh, expiry)


def create_session(engine: Engine, subject: SessionSubject, codec: TokenCodec) -> SessionTokens:
    """Only a trusted credential-verifying caller may supply subject; not a login endpoint."""
    try:
        scoped = _engine(engine)
        if not isinstance(subject, SessionSubject) or not isinstance(codec, TokenCodec):
            raise SessionError()
        checked = SessionSubject.model_validate(subject.model_dump(mode="python", warnings=False))
        with tenant_transaction(scoped, checked.organization_id) as c:
            result = create_session_in_transaction(c, checked, codec)
        return result
    except SessionError:
        raise
    except AccessDenied:
        raise SessionDenied() from None
    except (
        SQLAlchemyError,
        AuditWriteError,
        AccessControlError,
        ValidationError,
        ValueError,
        TypeError,
    ):
        raise SessionError() from None


def create_session_in_transaction(c, subject: SessionSubject, codec: TokenCodec) -> SessionTokens:
    """Trusted credential caller owns commit. Never publish the pair before that commit."""
    try:
        if not isinstance(subject, SessionSubject) or not isinstance(codec, TokenCodec):
            raise SessionError()
        if not c.engine.hide_parameters or c.engine.echo:
            raise SessionError()
        checked = SessionSubject.model_validate(subject.model_dump(mode="python", warnings=False))
        _setup(c)
        access = current_access(c, checked.organization_id, checked.user_id)
        if access.authorization_version != checked.expected_authorization_version:
            raise SessionDenied()
        now, session = _now(c), uuid4()
        expiry = now + timedelta(seconds=FAMILY_SECONDS)
        c.execute(
            insert(AuthSession).values(
                id=session,
                organization_id=checked.organization_id,
                user_id=checked.user_id,
                authorization_version=access.authorization_version,
                created_at=now,
                expires_at=expiry,
            )
        )
        result = _pair(
            c,
            codec,
            checked.organization_id,
            checked.user_id,
            session,
            access.authorization_version,
            now,
            expiry,
        )
        record_success(
            c,
            _event(
                checked.organization_id,
                checked.user_id,
                session,
                checked.request_id,
                "session.create",
            ),
        )
        return result
    except SessionError:
        raise
    except AccessDenied:
        raise SessionDenied() from None
    except (
        SQLAlchemyError,
        AuditWriteError,
        AccessControlError,
        ValidationError,
        ValueError,
        TypeError,
    ):
        raise SessionError() from None


def _refresh_mutation(engine, token, codec, *, logout):
    scoped = _engine(engine)
    route = parse_refresh(token)
    if not logout and not isinstance(codec, TokenCodec):
        raise SessionError()
    proven = False
    request = uuid4()
    denied = False
    result = None
    try:
        # Routing selects only credential candidates; no data/result/action before hash proof.
        with tenant_transaction(scoped, route.organization_id) as c:
            _setup(c)
            candidate = repo.refresh_record(
                c, route.organization_id, route.session_id, route.token_id
            )
            if candidate is None or not hmac.compare_digest(
                candidate["secret_hash"], refresh_digest(token)
            ):
                raise SessionDenied()
            if not access_repo.lock_access_read(c, route.organization_id):
                raise SessionError()
            repo.lock_session(c, route.session_id)
            row = repo.session_record(c, route.organization_id, route.session_id, update_lock=True)
            refresh = repo.refresh_record(
                c, route.organization_id, route.session_id, route.token_id
            )
            if (
                row is None
                or refresh is None
                or not hmac.compare_digest(
                    refresh["secret_hash"],
                    refresh_digest(token),
                )
            ):
                raise SessionDenied()
            proven = True
            now = _now(c)
            if logout:
                changed = repo.revoke(c, route.organization_id, route.session_id, now, "logout")
                if changed:
                    record_success(
                        c,
                        _event(
                            route.organization_id,
                            row["user_id"],
                            route.session_id,
                            request,
                            "session.revoke",
                        ),
                    )
                result = changed
            elif row["revoked_at"] is not None or now >= row["expires_at"]:
                raise SessionDenied()
            elif refresh["consumed_at"] is not None:
                repo.revoke(c, route.organization_id, route.session_id, now, "reuse")
                record_success(
                    c,
                    _event(
                        route.organization_id,
                        row["user_id"],
                        route.session_id,
                        request,
                        "session.reuse",
                        system=True,
                    ),
                )
                denied = True
            else:
                try:
                    access = current_access(c, route.organization_id, row["user_id"])
                    reason = (
                        "authorization_changed"
                        if access.authorization_version != row["authorization_version"]
                        else None
                    )
                except AccessDenied:
                    reason = "inactive"
                if reason is not None:
                    repo.revoke(c, route.organization_id, route.session_id, now, reason)
                    record_success(
                        c,
                        _event(
                            route.organization_id,
                            row["user_id"],
                            route.session_id,
                            request,
                            "session.revoke",
                            system=True,
                        ),
                    )
                    denied = True
                else:
                    if not repo.consume(
                        c, route.organization_id, route.session_id, route.token_id, now
                    ):
                        raise SessionError()
                    result = _pair(
                        c,
                        codec,
                        route.organization_id,
                        row["user_id"],
                        route.session_id,
                        row["authorization_version"],
                        max(now, row["created_at"]),
                        row["expires_at"],
                    )
                    record_success(
                        c,
                        _event(
                            route.organization_id,
                            row["user_id"],
                            route.session_id,
                            request,
                            "session.refresh",
                        ),
                    )
        # Reuse/invalidation must COMMIT their security effect before signalling denial.
        if denied:
            raise SessionDenied()
        return result
    except SessionDenied:
        if proven and not denied:
            try:
                _denial(scoped, route.organization_id, route.session_id, request)
            except AuditWriteError:
                raise SessionError() from None
        raise
    except SessionError:
        raise
    except (
        SQLAlchemyError,
        AuditWriteError,
        AccessControlError,
        ValidationError,
        ValueError,
        TypeError,
    ):
        raise SessionError() from None


def rotate_session(engine: Engine, refresh_token: SecretStr, codec: TokenCodec) -> SessionTokens:
    return _refresh_mutation(engine, refresh_token, codec, logout=False)


def revoke_session(engine: Engine, refresh_token: SecretStr) -> bool:
    """A proven refresh credential can revoke its own family even after access JWT expiry."""
    return _refresh_mutation(engine, refresh_token, None, logout=True)


def refresh_session_binding(engine: Engine, token: SecretStr) -> SessionBinding:
    """Family proof for CSRF bootstrap only; consumed history is NOT access authorization.

    This read never rotates/revokes credentials. POST refresh remains the reuse producer.
    """
    scoped = _engine(engine)
    route = parse_refresh(token)
    try:
        with tenant_transaction(scoped, route.organization_id) as c:
            _setup(c)
            candidate = repo.refresh_record(
                c, route.organization_id, route.session_id, route.token_id
            )
            if candidate is None or not hmac.compare_digest(
                candidate["secret_hash"], refresh_digest(token)
            ):
                raise SessionDenied()
            if not access_repo.lock_access_read(c, route.organization_id):
                raise SessionError()
            if not repo.lock_session(c, route.session_id, shared=True):
                raise SessionError()
            row = repo.session_record(c, route.organization_id, route.session_id)
            if row is None or row["revoked_at"] is not None or _now(c) >= row["expires_at"]:
                raise SessionDenied()
            access = current_access(c, route.organization_id, row["user_id"])
            if access.authorization_version != row["authorization_version"]:
                raise SessionDenied()
            return SessionBinding(route.organization_id, route.session_id, row["expires_at"])
    except SessionError:
        raise
    except AccessDenied:
        raise SessionDenied() from None
    except SQLAlchemyError, AccessControlError, ValueError, TypeError:
        raise SessionError() from None


@contextmanager
def authenticated_transaction(
    engine: Engine, access_token: SecretStr, codec: TokenCodec, *, write_access=False
):
    """Yield a fresh scope and connection; both locks live until caller transaction ends.

    Never retain the projection across transactions. Caller operation exceptions roll back
    normally; only authentication failures are handled here, not arbitrary business denials.
    Access writers acquire the exclusive organization lock before the session lock.
    """
    scoped = _engine(engine)
    if not isinstance(codec, TokenCodec):
        raise SessionError()
    claims = codec.decode_access(access_token)
    proven = False
    body_error = False
    request = uuid4()
    try:
        with tenant_transaction(scoped, claims.organization_id) as c:
            _setup(c)
            lock = (
                access_repo.try_lock_access_write if write_access else access_repo.lock_access_read
            )
            if not lock(c, claims.organization_id):
                raise SessionError()
            if not repo.lock_session(c, claims.session_id, shared=True):
                raise SessionError()
            row = repo.session_record(c, claims.organization_id, claims.session_id)
            if row is None or row["user_id"] != claims.user_id:
                raise SessionDenied()
            proven = True
            access = current_access(c, claims.organization_id, claims.user_id)
            now = _now(c)
            if (
                row["revoked_at"] is not None
                or now >= row["expires_at"]
                or int(now.timestamp()) >= claims.expires_at
                or access.authorization_version != claims.version
                or row["authorization_version"] != claims.version
                or claims.issued_at < int(row["created_at"].timestamp())
                or claims.expires_at > int(row["expires_at"].timestamp())
            ):
                raise SessionDenied()
            context = AuthenticatedContext(c, access, claims.session_id)
            # Caller exceptions must preserve their original type and normal rollback.
            try:
                yield context
            except BaseException:
                body_error = True
                raise
    except SessionDenied, AccessDenied:
        if body_error:
            raise
        if proven:
            try:
                _denial(scoped, claims.organization_id, claims.session_id, request)
            except AuditWriteError:
                raise SessionError() from None
        raise SessionDenied() from None
    except (
        SQLAlchemyError,
        AuditWriteError,
        AccessControlError,
        ValidationError,
        ValueError,
        TypeError,
    ):
        if body_error:
            raise
        raise SessionError() from None
