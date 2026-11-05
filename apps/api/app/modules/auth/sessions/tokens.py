"""PyJWT handles signatures; this module restricts the accepted protocol and claims."""

import base64
import hashlib
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

import jwt
from pydantic import SecretBytes, SecretStr

from app.modules.auth.sessions.errors import SessionDenied

ACCESS_SECONDS = 600
FAMILY_SECONDS = 7 * 86400
CLAIMS = {"iss", "aud", "sub", "org", "sid", "ver", "jti", "iat", "nbf", "exp"}


def canonical_uuid(value: str) -> UUID:
    parsed = UUID(value)
    if str(parsed) != value:
        raise ValueError("Noncanonical identity")
    return parsed


@dataclass(frozen=True)
class AccessClaims:
    organization_id: UUID
    user_id: UUID
    session_id: UUID
    version: int
    issued_at: int
    expires_at: int


@dataclass(frozen=True)
class RefreshRouting:
    organization_id: UUID
    session_id: UUID
    token_id: UUID


@dataclass(frozen=True)
class TokenCodec:
    key: SecretBytes = field(repr=False)

    def __post_init__(self):
        if not isinstance(self.key, SecretBytes) or len(self.key.get_secret_value()) != 32:
            raise ValueError("Invalid session signing key")

    def issue_access(
        self,
        org: UUID,
        user: UUID,
        session: UUID,
        version: int,
        now: datetime,
        family_expiry: datetime,
    ) -> SecretStr:
        if (
            not all(isinstance(value, UUID) for value in (org, user, session))
            or type(version) is not int
            or not 1 <= version <= 2**63 - 1
            or now.tzinfo is None
            or family_expiry.tzinfo is None
        ):
            raise SessionDenied()
        issued = int(now.timestamp())
        expires = min(issued + ACCESS_SECONDS, int(family_expiry.timestamp()))
        if expires <= issued:
            raise SessionDenied()
        return SecretStr(
            jwt.encode(
                dict(
                    iss="finsight-ai",
                    aud="finsight-api",
                    sub=str(user),
                    org=str(org),
                    sid=str(session),
                    ver=version,
                    jti=str(uuid4()),
                    iat=issued,
                    nbf=issued,
                    exp=expires,
                ),
                self.key.get_secret_value(),
                algorithm="HS256",
                headers={"typ": "at+jwt"},
            )
        )

    def decode_access(self, token: SecretStr) -> AccessClaims:
        try:
            if not isinstance(token, SecretStr):
                raise ValueError("Expected protected credential")
            raw = token.get_secret_value()
            if (
                not 1 <= len(raw) <= 4096
                or re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", raw) is None
            ):
                raise ValueError("Invalid token format")
            header = jwt.get_unverified_header(raw)
            if header != {"alg": "HS256", "typ": "at+jwt"}:
                raise ValueError("Unsupported token header")
            payload = jwt.decode(
                raw,
                self.key.get_secret_value(),
                algorithms=["HS256"],
                issuer="finsight-ai",
                audience="finsight-api",
                options={"require": sorted(CLAIMS), "strict_aud": True},
                leeway=0,
            )
            if set(payload) != CLAIMS:
                raise ValueError("Unexpected claims")
            if any(type(payload[name]) is not int for name in ("ver", "iat", "nbf", "exp")):
                raise ValueError("Invalid claim types")
            if (
                not 1 <= payload["ver"] <= 2**63 - 1
                or payload["nbf"] != payload["iat"]
                or not 0 < payload["exp"] - payload["iat"] <= ACCESS_SECONDS
            ):
                raise ValueError("Invalid claim bounds")
            canonical_uuid(payload["jti"])
            return AccessClaims(
                canonical_uuid(payload["org"]),
                canonical_uuid(payload["sub"]),
                canonical_uuid(payload["sid"]),
                payload["ver"],
                payload["iat"],
                payload["exp"],
            )
        except jwt.PyJWTError, ValueError, TypeError, AttributeError, OverflowError:
            raise SessionDenied() from None


def new_refresh(org: UUID, session: UUID) -> SecretStr:
    if not isinstance(org, UUID) or not isinstance(session, UUID):
        raise SessionDenied()
    return SecretStr(f"fsr1.{org.hex}.{session.hex}.{uuid4().hex}.{secrets.token_urlsafe(32)}")


def parse_refresh(token: SecretStr) -> RefreshRouting:
    try:
        if not isinstance(token, SecretStr):
            raise ValueError("Expected protected credential")
        raw = token.get_secret_value()
        if len(raw) != 147 or (
            re.fullmatch(r"fsr1\.[0-9a-f]{32}\.[0-9a-f]{32}\.[0-9a-f]{32}\.[A-Za-z0-9_-]{43}", raw)
            is None
        ):
            raise ValueError("Invalid refresh format")
        _, org, session, identifier, secret = raw.split(".")
        decoded = base64.urlsafe_b64decode(secret + "=")
        if len(decoded) != 32 or base64.urlsafe_b64encode(decoded).decode().rstrip("=") != secret:
            raise ValueError("Noncanonical secret")
        return RefreshRouting(UUID(hex=org), UUID(hex=session), UUID(hex=identifier))
    except ValueError, TypeError, AttributeError:
        raise SessionDenied() from None


def refresh_digest(token: SecretStr) -> str:
    parse_refresh(token)
    return hashlib.sha256(
        b"finsight.refresh.v1\0" + token.get_secret_value().encode("ascii")
    ).hexdigest()
