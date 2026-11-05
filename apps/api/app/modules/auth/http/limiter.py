"""Durable admission budgets; no raw addresses or account identifiers in PostgreSQL."""

import hashlib
import hmac

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.modules.auth.sessions.errors import SessionError

KINDS = {"csrf_ip", "login_ip", "login_account", "refresh_ip", "logout_ip", "me_ip"}


class RateLimited(RuntimeError):
    def __init__(self, retry_after: int):
        super().__init__("Authentication rate limited")
        self.retry_after = max(1, min(retry_after, 900))


class AuthLimiter:
    def __init__(self, engine, codec):
        self.engine = engine.execution_options(isolation_level="READ COMMITTED")
        self._key = hmac.digest(
            codec.key.get_secret_value(), b"finsight.auth.rate.key.v1", "sha256"
        )

    def digest(self, kind: str, scope: str) -> str:
        if kind not in KINDS or not isinstance(scope, str) or len(scope) > 512:
            raise SessionError()
        return hmac.new(
            self._key, kind.encode() + b"\0" + scope.encode("utf-8"), hashlib.sha256
        ).hexdigest()

    def consume(self, kind: str, scope: str) -> None:
        digest = self.digest(kind, scope)
        try:
            with self.engine.begin() as c:
                c.execute(text("SET LOCAL lock_timeout='1s'"))
                c.execute(text("SET LOCAL statement_timeout='3s'"))
                allowed, retry_after = c.execute(
                    text("SELECT allowed,retry_after FROM app.consume_auth_limit(:kind,:digest)"),
                    {"kind": kind, "digest": digest},
                ).one()
            if not allowed:
                raise RateLimited(retry_after)
        except SQLAlchemyError:
            raise SessionError() from None
