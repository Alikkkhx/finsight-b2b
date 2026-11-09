"""Authorized HTTP projection for the staff branch picker."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.modules.auth.http.router import SESSION_SECURITY
from app.modules.auth.http.staff_router import MANAGEMENT_ERRORS, staff_request
from app.modules.branches.directory import BranchDirectoryResponse, list_branches

router = APIRouter(
    prefix="/api/v1/branches",
    tags=["branches"],
    responses=MANAGEMENT_ERRORS,
)


@router.get(
    "",
    response_model=BranchDirectoryResponse,
    operation_id="listBranches",
    openapi_extra=SESSION_SECURITY,
)
def branch_directory(
    request: Request, limit: Annotated[int, Query(ge=1, le=100)] = 25, after: UUID | None = None
):
    with staff_request(request) as (context, _):
        return list_branches(
            context.connection, context.access.organization_id, limit=limit, after=after
        )
