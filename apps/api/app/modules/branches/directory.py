"""Small read-only branch directory for staff assignments."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Connection, select

from app.modules.branches.models import Branch


class BranchDirectoryEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    branch_code: str
    name: str
    status: Literal["active", "inactive"]


class BranchDirectoryResponse(BaseModel):
    items: list[BranchDirectoryEntry]
    next_cursor: UUID | None


def list_branches(
    connection: Connection, organization_id: UUID, *, limit: int, after: UUID | None
) -> BranchDirectoryResponse:
    """Read from the caller's authorized tenant transaction using UUID keyset pagination."""
    statement = select(Branch.id, Branch.branch_code, Branch.name, Branch.status).where(
        Branch.organization_id == organization_id
    )
    if after is not None:
        statement = statement.where(Branch.id > after)
    rows = connection.execute(statement.order_by(Branch.id).limit(limit + 1)).all()
    items = [BranchDirectoryEntry.model_validate(row) for row in rows[:limit]]
    return BranchDirectoryResponse(
        items=items,
        next_cursor=items[-1].id if len(rows) > limit else None,
    )
