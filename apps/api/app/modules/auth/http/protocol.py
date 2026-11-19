"""Small signed CSRF protocol, independent of HTTP handlers and database operations."""

import base64
import hmac
import ipaddress
import re
import secrets
import time
from dataclasses import dataclass
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import SecretStr

from app.modules.auth.sessions.tokens import FAMILY_SECONDS, TokenCodec


class AuthProtocolError(ValueError):
    def __init__(self):
        super().__init__("Invalid authentication protocol")


def canonical_origin(value: str, *, insecure: bool = False) -> str:
    try:
        parsed = urlsplit(value)
        if (
            not isinstance(value, str)
            or parsed.scheme not in ("http", "https")
            or parsed.username
            or parsed.password
            or not parsed.hostname
            or parsed.path
            or parsed.query
            or parsed.fragment
            or value != value.strip()
            or parsed.port is not None
            and not 1 <= parsed.port <= 65535
        ):
            raise ValueError()
        if parsed.scheme == "http" and (
            not insecure or parsed.hostname not in ("127.0.0.1", "::1", "localhost")
        ):
            raise ValueError()
        if insecure and parsed.hostname not in ("127.0.0.1", "::1", "localhost"):
            raise ValueError()
        if value != f"{parsed.scheme}://{parsed.netloc}" or parsed.netloc.lower() != parsed.netloc:
            raise ValueError()
        return value
    except ValueError, TypeError, AttributeError:
        raise AuthProtocolError() from None


def client_address(value: str) -> str:
    try:
        if not isinstance(value, str) or "%" in value:
            raise ValueError()
        address = ipaddress.ip_address(value)
        if address.version == 6 and address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        # Keep IPv6 privacy addresses within one network budget.
        return (
            str(ipaddress.ip_network(f"{address}/64", strict=False))
            if address.version == 6
            else str(address)
        )
    except ValueError, TypeError:
        raise AuthProtocolError() from None


@dataclass(frozen=True)
class CsrfBinding:
    organization_id: UUID
    session_id: UUID
    expires_at: int


class CsrfCodec:
    def __init__(self, codec: TokenCodec):
        self._key = hmac.digest(codec.key.get_secret_value(), b"finsight.csrf.key.v1", "sha256")

    def _mac(self, value: str) -> str:
        return (
            base64.urlsafe_b64encode(hmac.digest(self._key, value.encode("ascii"), "sha256"))
            .decode()
            .rstrip("=")
        )

    def issue(self, binding: CsrfBinding | None = None) -> str:
        now = int(time.time())
        scope = (
            "p" if binding is None else f"s.{binding.organization_id.hex}.{binding.session_id.hex}"
        )
        # A backwards wall-clock step can put a proven family beyond today's horizon.
        # Reissue with a shorter deadline; never extend the family or relax validation.
        expiry = now + 600 if binding is None else min(binding.expires_at, now + FAMILY_SECONDS)
        if not now < expiry <= now + FAMILY_SECONDS:
            raise AuthProtocolError()
        value = f"fsc1.{scope}.{secrets.token_urlsafe(32)}.{expiry}"
        return value + "." + self._mac(value)

    def validate(self, cookie: str, header: str, *, binding: CsrfBinding | None = None) -> str:
        try:
            if (
                not isinstance(cookie, str)
                or not isinstance(header, str)
                or not 1 <= len(cookie) <= 256
                or not hmac.compare_digest(cookie, header)
            ):
                raise ValueError()
            pieces = cookie.split(".")
            session = len(pieces) == 7 and pieces[1] == "s"
            preauth = len(pieces) == 5 and pieces[1] == "p"
            if not (session or preauth) or pieces[0] != "fsc1":
                raise ValueError()
            if session:
                if (
                    binding is None
                    or pieces[2] != binding.organization_id.hex
                    or pieces[3] != binding.session_id.hex
                ):
                    raise ValueError()
            elif binding is not None:
                raise ValueError()
            nonce, expires, signature = pieces[-3:]
            if (
                re.fullmatch(r"[A-Za-z0-9_-]{43}", nonce) is None
                or re.fullmatch(r"[0-9]{1,12}", expires) is None
            ):
                raise ValueError()
            deadline = int(expires)
            now = int(time.time())
            if not now < deadline <= now + (FAMILY_SECONDS if session else 600):
                raise ValueError()
            if session and deadline > binding.expires_at:
                raise ValueError()
            if not hmac.compare_digest(signature, self._mac(".".join(pieces[:-1]))):
                raise ValueError()
            return cookie
        except ValueError, TypeError, UnicodeError, AttributeError:
            raise AuthProtocolError() from None


def protected_cookie(value: str | None) -> SecretStr:
    if not isinstance(value, str) or not 1 <= len(value) <= 4096:
        raise AuthProtocolError()
    return SecretStr(value)
