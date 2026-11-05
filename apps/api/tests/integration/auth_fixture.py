"""Ephemeral synthetic operator fixture, only in the checks image, never startup seed."""

import json
import secrets
import sys
from uuid import UUID, uuid4

from app.db.connection import database_engine
from app.db.tenant import tenant_transaction
from app.modules.auth.bootstrap.schemas import BootstrapSpec
from app.modules.auth.bootstrap.service import bootstrap_organization
from pydantic import SecretStr
from sqlalchemy import text


def create_fixture():
    engine = database_engine("migrator")
    slug = "auth-smoke-" + uuid4().hex
    password = secrets.token_urlsafe(32)
    try:
        bank = bootstrap_organization(
            engine,
            BootstrapSpec(
                organization_slug=slug,
                organization_name="Synthetic auth acceptance fixture",
                admin_email="smoke@example.com",
            ),
            SecretStr(password),
        )
        return {
            "organization_id": str(bank.organization_id),
            "organization_slug": slug,
            "email": "smoke@example.com",
            "password": password,
        }
    finally:
        engine.dispose()


def remove_fixture(org, slug):
    engine = database_engine("migrator")
    try:
        if not slug.startswith("auth-smoke-") or len(slug) != 43:
            raise ValueError("Not an auth acceptance fixture")
        with tenant_transaction(engine, UUID(org)) as c:
            assert c.scalar(text("SELECT slug FROM app.organizations")) == slug
            for table in (
                "refresh_tokens",
                "auth_sessions",
                "user_permissions",
                "user_branch_grants",
                "user_scope",
                "user_roles",
                "roles",
                "audit_logs",
                "users",
                "branches",
            ):
                c.execute(text(f"DELETE FROM app.{table} WHERE organization_id=:org"), {"org": org})
            c.execute(text("DELETE FROM app.organizations WHERE id=:org"), {"org": org})
        with engine.connect() as c:
            assert (
                c.scalar(
                    text("SELECT count(*) FROM app.auth_routes WHERE organization_id=:org"),
                    {"org": org},
                )
                == 0
            )
    finally:
        engine.dispose()


if __name__ == "__main__":
    if sys.argv[1:] == ["create"]:
        # Captured by the owned browser driver, never streamed to the console/artifacts.
        print(json.dumps(create_fixture()))
    elif len(sys.argv) == 4 and sys.argv[1] == "remove":
        remove_fixture(sys.argv[2], sys.argv[3])
    else:
        raise SystemExit("Unsupported fixture operation")
