"""Stable HTTP errors contain public codes, never exception/validation inputs."""

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse


class ErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    request_id: str
    details: list[str] = Field(default_factory=list)


def error_response(
    request_id: str,
    status: int,
    code: str,
    message: str,
    details: list[str] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    payload = ErrorResponse(
        code=code, message=message, request_id=request_id, details=details or []
    )
    return JSONResponse(status_code=status, content=payload.model_dump(), headers=headers)


async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    code, message = {
        400: ("BAD_REQUEST", "Invalid request."),
        401: ("UNAUTHENTICATED", "Authentication required."),
        403: ("FORBIDDEN", "Access denied."),
        404: ("NOT_FOUND", "Resource not found."),
        405: ("METHOD_NOT_ALLOWED", "Method not allowed."),
        429: ("RATE_LIMITED", "Too many requests."),
    }.get(exc.status_code, ("HTTP_ERROR", "Request could not be completed."))
    # Preserve only protocol headers needed by current framework responses.
    headers = {k: v for k, v in (exc.headers or {}).items() if k.lower() == "allow"}
    return error_response(request.state.request_id, exc.status_code, code, message, headers=headers)


async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    return error_response(
        request.state.request_id, 422, "VALIDATION_ERROR", "Request validation failed."
    )
