"""Authenticated CSV transport that stages bytes before opening the write transaction."""

import asyncio
import codecs
import re
from hashlib import sha256
from tempfile import TemporaryFile
from time import monotonic
from typing import Annotated, BinaryIO
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from starlette.responses import JSONResponse

from app.core.errors import RESPONSE_HEADERS, ErrorResponse, error_response
from app.modules.auth.http.cookies import access_cookie, check_access_csrf
from app.modules.auth.http.limiter import RateLimited
from app.modules.auth.http.router import MUTATION_HEADERS, SESSION_SECURITY
from app.modules.datasets.csv_preview import CsvDelimiter
from app.modules.datasets.upload_schemas import (
    DatasetKind,
    FileName,
    IdempotencyKey,
    UploadCommand,
    UploadResponse,
)
from app.modules.datasets.upload_service import UploadError, preflight_upload, upload_csv

router = APIRouter(prefix="/api/v1/datasets", tags=["datasets"])

_BODY_SECONDS = 30
_TEXT_CHUNK_BYTES = 128 * 1024
_CSV_CONTROLS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_UPLOAD_ERRORS = {
    status: {"model": ErrorResponse, "headers": RESPONSE_HEADERS}
    for status in (400, 401, 403, 404, 408, 409, 413, 415, 422, 429, 503)
}
_UPLOAD_BODY = {
    "requestBody": {
        "required": True,
        "description": "Raw UTF-8 CSV bytes. The maximum upload size is 25 MiB.",
        "content": {"text/csv": {"schema": {"type": "string", "format": "binary"}}},
    }
}


def _invalid_csv() -> UploadError:
    return UploadError(422, "INVALID_CSV", "The CSV body must contain nonblank UTF-8 text.")


async def _stage_csv(
    request: Request, target: BinaryIO, *, maximum: int, declared: int | None
) -> tuple[int, str]:
    """Validate the text envelope and preserve original bytes, including an optional BOM."""
    decoder = codecs.getincrementaldecoder("utf-8-sig")(errors="strict")
    digest = sha256()
    size = 0
    contains_text = False
    deadline = monotonic() + _BODY_SECONDS
    stream = request.stream()

    def check_text(value: str) -> None:
        nonlocal contains_text
        if _CSV_CONTROLS.search(value) is not None:
            raise _invalid_csv()
        contains_text = contains_text or bool(value.strip())

    def append(chunk: bytes) -> None:
        view = memoryview(chunk)
        for offset in range(0, len(view), _TEXT_CHUNK_BYTES):
            part = view[offset : offset + _TEXT_CHUNK_BYTES]
            check_text(decoder.decode(part))
            if target.write(part) != len(part):
                raise OSError("Incomplete upload staging write")
            digest.update(part)

    try:
        while True:
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError()
            try:
                chunk = await asyncio.wait_for(anext(stream), remaining)
            except StopAsyncIteration:
                break
            if not chunk:
                continue
            size += len(chunk)
            if size > maximum:
                raise UploadError(413, "REQUEST_TOO_LARGE", "Request body is too large.")
            if declared is not None and size > declared:
                raise UploadError(400, "BAD_REQUEST", "Invalid request body length.")
            await run_in_threadpool(append, chunk)
        check_text(decoder.decode(b"", final=True))
    except TimeoutError:
        raise UploadError(
            408, "REQUEST_TIMEOUT", "The upload body did not arrive in time."
        ) from None
    except ClientDisconnect:
        raise UploadError(400, "BAD_REQUEST", "The upload body was interrupted.") from None
    except UnicodeDecodeError:
        raise _invalid_csv() from None

    if declared is not None and size != declared:
        raise UploadError(400, "BAD_REQUEST", "Invalid request body length.")
    if not contains_text:
        raise _invalid_csv()
    await run_in_threadpool(target.seek, 0)
    return size, digest.hexdigest()


@router.post(
    "/uploads",
    response_model=UploadResponse,
    status_code=201,
    operation_id="uploadDatasetCsv",
    responses={201: {"headers": RESPONSE_HEADERS}, **_UPLOAD_ERRORS},
    openapi_extra=SESSION_SECURITY | MUTATION_HEADERS | _UPLOAD_BODY,
)
async def upload_dataset_csv(
    request: Request,
    branch_id: Annotated[UUID, Query(description="Branch that owns the dataset.")],
    kind: Annotated[DatasetKind, Query()],
    file_name: Annotated[
        FileName, Query(description="CSV basename ending in .csv, without directories.")
    ],
    idempotency_key: Annotated[IdempotencyKey, Header(alias="Idempotency-Key")],
    dataset_id: Annotated[
        UUID | None, Query(description="Existing dataset for a new version.")
    ] = None,
    delimiter: Annotated[
        CsvDelimiter, Query(description="Delimiter for the background parse.")
    ] = "comma",
) -> UploadResponse | JSONResponse:
    token = access_cookie(request)
    check_access_csrf(request, token)
    resources = request.app.state.auth_resources
    request_id = request.state.request_id
    slots = request.app.state.dataset_file_slots
    try:
        command = UploadCommand(
            branch_id=branch_id,
            kind=kind,
            file_name=file_name,
            dataset_id=dataset_id,
            idempotency_key=idempotency_key,
            delimiter=delimiter,
        )
    except ValidationError:
        return error_response(request_id, 422, "VALIDATION_ERROR", "Request validation failed.")

    try:
        await run_in_threadpool(
            preflight_upload, resources.engine, token, resources.codec, command, UUID(request_id)
        )
        if not slots.acquire(blocking=False):
            raise RateLimited(1)
        try:
            with TemporaryFile(mode="w+b") as source:
                size, checksum = await _stage_csv(
                    request,
                    source,
                    maximum=request.app.state.settings.s3_max_object_bytes,
                    declared=request.state.upload_content_length,
                )
                return await run_in_threadpool(
                    upload_csv,
                    resources.engine,
                    token,
                    resources.codec,
                    request.app.state.health_resources.storage,
                    command,
                    source,
                    size=size,
                    checksum=checksum,
                    request_id=UUID(request_id),
                )
        finally:
            slots.release()
    except UploadError as error:
        return error_response(request_id, error.status, error.code, error.message)
    except OSError, ValidationError:
        return error_response(request_id, 503, "UPLOAD_UNAVAILABLE", "Upload service unavailable.")
