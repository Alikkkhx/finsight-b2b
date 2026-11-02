"""Technical probes only; synchronous SQL runs in FastAPI's worker thread pool."""

import logging
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.core.errors import RESPONSE_HEADERS, ErrorResponse, error_response
from app.core.logging import event
from app.db.connection import database_url

router = APIRouter(tags=["health"])


class LiveResponse(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)
    status: Literal["alive"] = "alive"


class ReadyChecks(BaseModel):
    postgresql: Literal["up"]


class ReadyResponse(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)
    status: Literal["ready"] = "ready"
    checks: ReadyChecks


def health_engine(settings: Settings) -> Engine:
    return create_engine(
        database_url("runtime", settings=settings),
        hide_parameters=True,
        pool_size=2,
        max_overflow=0,
        pool_timeout=1,
        pool_pre_ping=True,
        connect_args={
            "connect_timeout": 3,
            "options": "-c statement_timeout=1000 -c lock_timeout=1000",
        },
    )


@router.get("/health/live", response_model=LiveResponse, operation_id="health_live")
async def live() -> LiveResponse:
    return LiveResponse()


@router.get(
    "/health/ready",
    response_model=ReadyResponse,
    operation_id="health_ready",
    responses={503: {"model": ErrorResponse, "headers": RESPONSE_HEADERS}},
)
def ready(request: Request):
    try:
        with request.app.state.health_engine.connect() as connection:
            allowed = connection.scalar(
                text(
                    "SELECT current_user = 'finsight_runtime' "
                    "AND NOT rolsuper AND NOT rolbypassrls "
                    "FROM pg_roles WHERE rolname = current_user"
                )
            )
            if allowed is True:
                return ReadyResponse(checks={"postgresql": "up"})
    except SQLAlchemyError:
        pass
    event(
        "dependency_unavailable",
        level=logging.WARNING,
        request_id=request.state.request_id,
        code="POSTGRESQL_UNAVAILABLE",
    )
    return error_response(
        request.state.request_id,
        503,
        "DEPENDENCY_UNAVAILABLE",
        "Required service is unavailable.",
        ["postgresql_unavailable"],
    )
