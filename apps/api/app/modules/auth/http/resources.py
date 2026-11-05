"""API-owned auth resources; no sockets or secrets are opened by module import."""

import secrets
from contextlib import contextmanager
from dataclasses import dataclass, field
from threading import BoundedSemaphore

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from app.db.connection import ROOT, database_url
from app.modules.auth.http.limiter import AuthLimiter
from app.modules.auth.http.protocol import CsrfCodec
from app.modules.auth.passwords import hash_password
from app.modules.auth.sessions.config import load_codec
from app.modules.auth.sessions.tokens import TokenCodec


@dataclass
class AuthResources:
    engine: Engine = field(repr=False)
    codec: TokenCodec = field(repr=False)
    csrf: CsrfCodec = field(repr=False)
    limiter: AuthLimiter = field(repr=False)
    dummy_hash: str = field(repr=False)
    password_slots: BoundedSemaphore = field(repr=False)


@contextmanager
def auth_resources(settings):
    path = settings.session_key_file
    codec = load_codec(path if path.is_absolute() else ROOT / path)
    engine = create_engine(
        database_url("runtime", settings=settings),
        hide_parameters=True,
        pool_pre_ping=True,
        pool_size=4,
        max_overflow=0,
        pool_timeout=1,
        connect_args={"connect_timeout": 3},
    )
    try:
        yield AuthResources(
            engine,
            codec,
            CsrfCodec(codec),
            AuthLimiter(engine, codec),
            hash_password(secrets.token_urlsafe(32)),
            BoundedSemaphore(2),
        )
    finally:
        engine.dispose()
