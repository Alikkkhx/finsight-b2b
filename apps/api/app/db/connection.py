"""Role-specific PostgreSQL connections with passwords kept out of URLs in config."""

from pathlib import Path
from typing import Literal

from sqlalchemy import URL, create_engine
from sqlalchemy.engine import Engine

from app.core.config import DatabaseSettings

ROOT = Path(__file__).resolve().parents[4]
DatabaseRole = Literal["runtime", "migrator"]


def database_url(
    role: DatabaseRole = "runtime", *, settings: DatabaseSettings | None = None
) -> URL:
    if role not in ("runtime", "migrator"):
        raise ValueError("Unsupported database role")
    settings = settings if settings is not None else DatabaseSettings()
    directory = settings.db_secret_dir
    if not directory.is_absolute():
        directory = ROOT / directory
    path = directory / f"{role}-password"
    try:
        password = path.read_text(encoding="utf-8").strip()
    except OSError:
        raise ValueError("Database credential file is missing or unreadable") from None
    if len(password) < 32:
        raise ValueError("Database credential file is invalid")
    return URL.create(
        "postgresql+psycopg",
        username=f"finsight_{role}",
        password=password,
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
    )


def database_engine(role: DatabaseRole = "runtime") -> Engine:
    return create_engine(
        database_url(role),
        hide_parameters=True,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5},
    )
