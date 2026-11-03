"""Transaction boundary for an organization already verified by a trusted caller."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import Engine, text
from sqlalchemy.engine import Connection


@contextmanager
def tenant_transaction(engine: Engine, organization_id: UUID) -> Iterator[Connection]:
    """Own the transaction; never accept an unverified request tenant as authorization.

    RLS is defense in depth against missing repository predicates. The runtime DB
    credential can set this context, so it must remain private to trusted backend code.
    User/session/branch authorization is a separate, forthcoming service boundary.
    """
    if not isinstance(organization_id, UUID):
        raise TypeError("Tenant context requires a verified UUID")
    with engine.begin() as connection:
        connection.execute(
            text("SELECT set_config('app.organization_id', :organization_id, true)"),
            {"organization_id": str(organization_id)},
        )
        yield connection
