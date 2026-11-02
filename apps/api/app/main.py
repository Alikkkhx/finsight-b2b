"""FastAPI factory. Importing this module does not read secrets or open connections."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from app.core.config import ConfigurationError, Settings, load_settings
from app.core.errors import RESPONSE_HEADERS, ErrorResponse, http_error, validation_error
from app.core.logging import event
from app.core.middleware import RequestContextMiddleware
from app.health import health_engine, router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings if settings is not None else load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            engine = health_engine(settings)
        except OSError, ValueError:
            event("configuration_invalid", level=logging.ERROR, code="INVALID_DB_CREDENTIALS")
            raise ConfigurationError("API database credentials are missing or invalid") from None
        app.state.health_engine = engine
        event("api_started")
        try:
            yield
        finally:
            engine.dispose()
            event("api_stopped")

    app = FastAPI(
        title="FinSight AI API",
        version="0.0.0",
        debug=False,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/v1/openapi.json",
        redirect_slashes=False,
        responses={
            200: {"headers": RESPONSE_HEADERS},
            **{
                code: {"model": ErrorResponse, "headers": RESPONSE_HEADERS}
                for code in (404, 405, 422, 500)
            },
        },
    )
    app.add_middleware(RequestContextMiddleware)
    app.add_exception_handler(HTTPException, http_error)
    app.add_exception_handler(RequestValidationError, validation_error)
    app.include_router(router)
    return app
